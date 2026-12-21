// SPDX-License-Identifier: GPL-3.0-only
//! Self-update support for the native Arch Linux package.
//!
//! The updater accepts releases only from this repository, downloads the
//! exact x86_64 package published for a strict package-version tag, verifies
//! its SHA-256 and pacman metadata, then delegates the transaction to pkexec.
//! It never invokes a shell and never touches the Agent or its runtimes.

use std::cmp::Ordering;
use std::fs::{self, DirBuilder};
use std::os::unix::fs::DirBuilderExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use serde_json::Value;

const RELEASE_API_URL: &str = "https://api.github.com/repos/kaio2571/IAlocal/releases?per_page=100";
const RELEASE_TAG_PREFIX: &str = "launcher-v";
const RELEASE_DOWNLOAD_PREFIX: &str = "https://github.com/kaio2571/IAlocal/releases/download/";
const MAX_RELEASE_JSON_BYTES: usize = 4 * 1024 * 1024;
const MAX_CHECKSUM_BYTES: u64 = 4096;
const MAX_PACKAGE_BYTES: u64 = 150 * 1024 * 1024;
const DOWNLOAD_TIMEOUT_SECONDS: &str = "600";
const INSTALL_TIMEOUT: Duration = Duration::from_secs(600);

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReleaseInfo {
    pub latest_version: String,
    pub package_name: String,
    package_url: String,
    checksum_url: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum UpdateCheck {
    UpToDate { current_version: String },
    Available(ReleaseInfo),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
struct PackageVersion {
    major: u64,
    minor: u64,
    patch: u64,
    release: u64,
}

impl PackageVersion {
    fn parse(value: &str) -> Option<Self> {
        let (upstream, release) = value.split_once('-')?;
        if release.is_empty()
            || !release.bytes().all(|byte| byte.is_ascii_digit())
            || (release.len() > 1 && release.starts_with('0'))
        {
            return None;
        }

        let mut components = upstream.split('.');
        let major = parse_component(components.next()?)?;
        let minor = parse_component(components.next()?)?;
        let patch = parse_component(components.next()?)?;
        if components.next().is_some() {
            return None;
        }

        Some(Self {
            major,
            minor,
            patch,
            release: release.parse().ok()?,
        })
    }
}

fn parse_component(value: &str) -> Option<u64> {
    if value.is_empty()
        || !value.bytes().all(|byte| byte.is_ascii_digit())
        || (value.len() > 1 && value.starts_with('0'))
    {
        return None;
    }
    value.parse().ok()
}

fn installed_package_version() -> Result<String, String> {
    let output = Command::new("pacman")
        .args(["-Q", "ialocal-launcher"])
        .stdin(Stdio::null())
        .output()
        .map_err(|_| {
            "Não foi possível executar pacman para identificar a versão instalada.".to_string()
        })?;

    if !output.status.success() {
        return Err("O Launcher não está instalado como pacote pacman; a atualização integrada exige a instalação oficial do pacote Arch.".to_string());
    }

    parse_package_query(&String::from_utf8_lossy(&output.stdout))
        .ok_or_else(|| "O pacman retornou uma identificação de pacote inválida.".to_string())
}

fn current_package_version() -> Result<String, String> {
    match installed_package_version() {
        Ok(version) => Ok(version),
        Err(_) => {
            let build_version =
                option_env!("IALOCAL_LAUNCHER_PACKAGE_VERSION").unwrap_or("0.1.0-0");
            PackageVersion::parse(build_version)
                .map(|_| build_version.to_string())
                .ok_or_else(|| {
                    "Não foi possível determinar a versão atual do Launcher.".to_string()
                })
        }
    }
}

fn parse_package_query(output: &str) -> Option<String> {
    let mut fields = output.split_whitespace();
    if fields.next()? != "ialocal-launcher" {
        return None;
    }
    let version = fields.next()?;
    if fields.next().is_some() || PackageVersion::parse(version).is_none() {
        return None;
    }
    Some(version.to_string())
}

pub fn check_for_update() -> Result<UpdateCheck, String> {
    if std::env::consts::ARCH != "x86_64" {
        return Err(
            "O canal de atualização atual publica somente pacotes Arch Linux x86_64.".to_string(),
        );
    }

    let current_version = current_package_version()?;
    let current = PackageVersion::parse(&current_version).ok_or_else(|| {
        "A versão instalada não segue o formato esperado pelo pacote Arch.".to_string()
    })?;

    let response = request_release_metadata()?;
    let release = parse_release_list(&response)?;
    let latest = PackageVersion::parse(&release.latest_version).ok_or_else(|| {
        "A versão publicada não segue o formato esperado pelo pacote Arch.".to_string()
    })?;

    match latest.cmp(&current) {
        Ordering::Greater => Ok(UpdateCheck::Available(release)),
        Ordering::Equal | Ordering::Less => Ok(UpdateCheck::UpToDate { current_version }),
    }
}

fn request_release_metadata() -> Result<Value, String> {
    let output = Command::new("curl")
        .args([
            "--silent",
            "--show-error",
            "--location",
            "--max-redirs",
            "3",
            "--connect-timeout",
            "10",
            "--max-time",
            "30",
            "--max-filesize",
            "4194304",
            "--proto",
            "=https",
            "--proto-redir",
            "=https",
            "--header",
            "Accept: application/vnd.github+json",
            "--user-agent",
            "IAlocal-Launcher-Updater/1",
            "--write-out",
            "\n%{http_code}",
            RELEASE_API_URL,
        ])
        .stdin(Stdio::null())
        .output()
        .map_err(|_| "curl não está disponível para consultar as atualizações.".to_string())?;

    if !output.status.success() {
        return Err("Não foi possível consultar a versão publicada no GitHub. Verifique a conexão e tente novamente.".to_string());
    }
    if output.stdout.len() > MAX_RELEASE_JSON_BYTES + 16 {
        return Err("A resposta de atualização excedeu o limite permitido.".to_string());
    }

    let response = String::from_utf8(output.stdout)
        .map_err(|_| "O GitHub retornou metadados em formato inválido.".to_string())?;
    let (body, status) = response
        .rsplit_once('\n')
        .ok_or_else(|| "A resposta do GitHub não contém o status HTTP.".to_string())?;
    match status.trim() {
        "200" => serde_json::from_str(body)
            .map_err(|_| "O GitHub retornou JSON de release inválido.".to_string()),
        "404" => Err("O GitHub não retornou a lista de releases do repositório.".to_string()),
        other => Err(format!("A consulta de atualização retornou HTTP {other}.")),
    }
}

fn parse_release_list(payload: &Value) -> Result<ReleaseInfo, String> {
    let releases = payload
        .as_array()
        .ok_or_else(|| "O GitHub retornou uma lista de releases inválida.".to_string())?;

    let selected = releases
        .iter()
        .filter(|release| {
            release.get("prerelease").and_then(Value::as_bool) != Some(true)
                && release.get("draft").and_then(Value::as_bool) != Some(true)
        })
        .filter_map(|release| {
            let tag = release.get("tag_name")?.as_str()?;
            let version = tag.strip_prefix(RELEASE_TAG_PREFIX)?;
            let parsed = PackageVersion::parse(version)?;
            Some((parsed, release))
        })
        .max_by_key(|(version, _)| *version)
        .map(|(_, release)| release)
        .ok_or_else(|| {
            "Ainda não existe uma versão estável do Launcher publicada para atualização."
                .to_string()
        })?;

    parse_release(selected)
}

fn parse_release(payload: &Value) -> Result<ReleaseInfo, String> {
    if payload.get("prerelease").and_then(Value::as_bool) == Some(true)
        || payload.get("draft").and_then(Value::as_bool) == Some(true)
    {
        return Err("A release encontrada não é uma versão estável publicada.".to_string());
    }

    let tag = payload
        .get("tag_name")
        .and_then(Value::as_str)
        .ok_or_else(|| "A release não informa uma tag de versão.".to_string())?;
    let version = tag
        .strip_prefix(RELEASE_TAG_PREFIX)
        .ok_or_else(|| "A tag da release não pertence ao canal oficial do Launcher.".to_string())?;
    if PackageVersion::parse(version).is_none() {
        return Err("A tag da release contém uma versão inválida.".to_string());
    }

    let prefix = format!("{RELEASE_DOWNLOAD_PREFIX}{tag}/");
    let expected_package = format!("ialocal-launcher-{version}-x86_64.pkg.tar.zst");
    let expected_checksum = format!("{expected_package}.sha256");
    let assets = payload
        .get("assets")
        .and_then(Value::as_array)
        .ok_or_else(|| "A release não contém a lista de arquivos.".to_string())?;

    let package = assets
        .iter()
        .find(|asset| asset.get("name").and_then(Value::as_str) == Some(&expected_package))
        .ok_or_else(|| "A release não contém o pacote Arch x86_64 esperado.".to_string())?;
    let checksum = assets
        .iter()
        .find(|asset| asset.get("name").and_then(Value::as_str) == Some(&expected_checksum))
        .ok_or_else(|| "A release não contém o checksum SHA-256 do pacote.".to_string())?;

    let package_url = validated_asset_url(package, &expected_package, &prefix)?;
    let checksum_url = validated_asset_url(checksum, &expected_checksum, &prefix)?;

    Ok(ReleaseInfo {
        latest_version: version.to_string(),
        package_name: expected_package,
        package_url,
        checksum_url,
    })
}

fn validated_asset_url(
    asset: &Value,
    expected_name: &str,
    release_prefix: &str,
) -> Result<String, String> {
    let url = asset
        .get("browser_download_url")
        .and_then(Value::as_str)
        .ok_or_else(|| format!("O GitHub não forneceu a URL de {expected_name}."))?;
    let expected_url = format!("{release_prefix}{expected_name}");
    if url != expected_url {
        return Err(format!(
            "A URL publicada para {expected_name} não corresponde ao canal oficial."
        ));
    }
    Ok(url.to_string())
}

pub fn install_update(release: &ReleaseInfo) -> Result<(), String> {
    let installed = installed_package_version()?;
    let installed_version = PackageVersion::parse(&installed)
        .ok_or_else(|| "A versão instalada não é reconhecida.".to_string())?;
    let target_version = PackageVersion::parse(&release.latest_version)
        .ok_or_else(|| "A versão de destino não é reconhecida.".to_string())?;
    if target_version <= installed_version {
        return Err("O Launcher já está nessa versão ou em uma versão mais recente.".to_string());
    }

    validate_package_filename(&release.package_name, &release.latest_version)?;
    let temporary = TemporaryUpdateDirectory::create()?;
    let package_path = temporary.path.join(&release.package_name);
    let checksum_path = temporary
        .path
        .join(format!("{}.sha256", release.package_name));

    download_to_file(
        &release.package_url,
        &package_path,
        MAX_PACKAGE_BYTES,
        DOWNLOAD_TIMEOUT_SECONDS,
    )?;
    download_to_file(
        &release.checksum_url,
        &checksum_path,
        MAX_CHECKSUM_BYTES,
        "30",
    )?;

    let checksum_text = fs::read_to_string(&checksum_path)
        .map_err(|_| "Não foi possível ler o checksum publicado.".to_string())?;
    verify_sha256(&package_path, &release.package_name, &checksum_text)?;
    verify_package_metadata(&package_path, &release.latest_version)?;
    install_package(&package_path)?;

    Ok(())
}

fn validate_package_filename(name: &str, version: &str) -> Result<(), String> {
    let expected = format!("ialocal-launcher-{version}-x86_64.pkg.tar.zst");
    if name != expected
        || !name
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || b".-_".contains(&byte))
    {
        return Err("O nome do pacote de atualização é inválido.".to_string());
    }
    Ok(())
}

fn download_to_file(
    url: &str,
    destination: &Path,
    maximum_bytes: u64,
    timeout_seconds: &str,
) -> Result<(), String> {
    if !url.starts_with(RELEASE_DOWNLOAD_PREFIX)
        || url.bytes().any(|byte| byte.is_ascii_whitespace())
    {
        return Err("A origem do download não pertence ao canal oficial.".to_string());
    }

    let maximum_size = maximum_bytes.to_string();
    let output = Command::new("curl")
        .args([
            "--silent",
            "--show-error",
            "--location",
            "--fail",
            "--max-redirs",
            "5",
            "--connect-timeout",
            "20",
            "--max-time",
            timeout_seconds,
            "--max-filesize",
        ])
        .arg(maximum_size)
        .args(["--proto", "=https", "--proto-redir", "=https", "--output"])
        .arg(destination)
        .arg("--")
        .arg(url)
        .stdin(Stdio::null())
        .status()
        .map_err(|_| "curl não está disponível para baixar a atualização.".to_string())?;

    if !output.success() {
        return Err("O download da atualização falhou ou foi interrompido.".to_string());
    }

    let metadata = fs::symlink_metadata(destination)
        .map_err(|_| "O arquivo baixado não foi encontrado.".to_string())?;
    if !metadata.file_type().is_file() || metadata.len() == 0 || metadata.len() > maximum_bytes {
        return Err("O arquivo baixado está vazio ou excede o limite de tamanho.".to_string());
    }
    Ok(())
}

fn checksum_digest<'a>(checksum_text: &'a str, package_name: &str) -> Option<&'a str> {
    let mut fields = checksum_text.split_whitespace();
    let digest = fields.next()?;
    let filename = fields.next()?.trim_start_matches('*');
    if fields.next().is_some()
        || digest.len() != 64
        || !digest.bytes().all(|byte| byte.is_ascii_hexdigit())
        || filename != package_name
    {
        return None;
    }
    Some(digest)
}

fn verify_sha256(
    package_path: &Path,
    package_name: &str,
    checksum_text: &str,
) -> Result<(), String> {
    let expected = checksum_digest(checksum_text, package_name)
        .ok_or_else(|| "O arquivo de checksum não corresponde ao pacote esperado.".to_string())?;

    let output = Command::new("sha256sum")
        .arg("--")
        .arg(package_path)
        .stdin(Stdio::null())
        .output()
        .map_err(|_| "sha256sum não está disponível para validar o pacote.".to_string())?;
    if !output.status.success() {
        return Err("Não foi possível calcular o SHA-256 do pacote.".to_string());
    }
    let actual = String::from_utf8_lossy(&output.stdout)
        .split_whitespace()
        .next()
        .unwrap_or_default()
        .to_ascii_lowercase();
    if actual != expected.to_ascii_lowercase() {
        return Err("A validação SHA-256 falhou. O pacote não será instalado.".to_string());
    }
    Ok(())
}

fn verify_package_metadata(package_path: &Path, expected_version: &str) -> Result<(), String> {
    let output = Command::new("pacman")
        .arg("-Qp")
        .arg("--")
        .arg(package_path)
        .stdin(Stdio::null())
        .output()
        .map_err(|_| {
            "Não foi possível executar pacman para validar o pacote baixado.".to_string()
        })?;
    if !output.status.success() {
        return Err("O arquivo baixado não é um pacote Arch válido.".to_string());
    }

    let actual = parse_package_query(&String::from_utf8_lossy(&output.stdout))
        .ok_or_else(|| "O pacote baixado não é o ialocal-launcher esperado.".to_string())?;
    if actual != expected_version {
        return Err("A versão interna do pacote não corresponde à versão publicada.".to_string());
    }
    Ok(())
}

fn install_package(package_path: &Path) -> Result<(), String> {
    let mut child = Command::new("pkexec")
        .arg("/usr/bin/pacman")
        .arg("-U")
        .arg("--noconfirm")
        .arg(package_path)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| {
            "pkexec não está disponível. Instale e configure o polkit para autorizar a atualização."
                .to_string()
        })?;

    let started = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(status)) if status.success() => return Ok(()),
            Ok(Some(_)) => {
                return Err("A instalação foi cancelada ou o polkit/pacman recusou a transação. Nenhum outro componente foi alterado.".to_string());
            }
            Ok(None) => {}
            Err(_) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err("Não foi possível acompanhar a transação do pacman.".to_string());
            }
        }

        if started.elapsed() >= INSTALL_TIMEOUT {
            let _ = child.kill();
            let _ = child.wait();
            return Err("A autorização ou instalação excedeu o limite de tempo.".to_string());
        }
        thread::sleep(Duration::from_millis(100));
    }
}

struct TemporaryUpdateDirectory {
    path: PathBuf,
}

impl TemporaryUpdateDirectory {
    fn create() -> Result<Self, String> {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_err(|_| "O relógio do sistema retornou um valor inválido.".to_string())?
            .as_nanos();
        let path = std::env::temp_dir().join(format!(
            "ialocal-launcher-update-{}-{nonce}",
            std::process::id()
        ));

        let mut builder = DirBuilder::new();
        builder.recursive(false);
        builder.mode(0o700);
        builder.create(&path).map_err(|_| {
            "Não foi possível criar o diretório temporário privado da atualização.".to_string()
        })?;

        Ok(Self { path })
    }
}

impl Drop for TemporaryUpdateDirectory {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.path);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn release_payload(version: &str) -> Value {
        let tag = format!("launcher-v{version}");
        let package = format!("ialocal-launcher-{version}-x86_64.pkg.tar.zst");
        json!({
            "tag_name": tag,
            "prerelease": false,
            "draft": false,
            "assets": [
                {
                    "name": package,
                    "browser_download_url": format!(
                        "https://github.com/kaio2571/IAlocal/releases/download/{tag}/{package}"
                    )
                },
                {
                    "name": format!("{package}.sha256"),
                    "browser_download_url": format!(
                        "https://github.com/kaio2571/IAlocal/releases/download/{tag}/{package}.sha256"
                    )
                }
            ]
        })
    }

    #[test]
    fn package_version_comparison_uses_numeric_components_and_pkgrel() {
        assert!(
            PackageVersion::parse("0.1.0-20").unwrap() > PackageVersion::parse("0.1.0-19").unwrap()
        );
        assert!(
            PackageVersion::parse("0.2.0-1").unwrap() > PackageVersion::parse("0.1.9-99").unwrap()
        );
        assert!(
            PackageVersion::parse("0.1.0-19").unwrap() < PackageVersion::parse("0.1.1-1").unwrap()
        );
    }

    #[test]
    fn rejects_versions_outside_the_supported_arch_package_format() {
        for invalid in ["0.1.0", "0.1-2", "0.1.0-beta-1", "00.1.0-1", "0.1.0-01"] {
            assert!(PackageVersion::parse(invalid).is_none(), "{invalid}");
        }
    }

    #[test]
    fn parses_only_the_expected_pacman_package() {
        assert_eq!(
            parse_package_query("ialocal-launcher 0.1.0-19\n"),
            Some("0.1.0-19".to_string())
        );
        assert_eq!(parse_package_query("another-package 0.1.0-19\n"), None);
    }

    #[test]
    fn accepts_official_release_assets_for_the_exact_arch_package() {
        let release = parse_release(&release_payload("0.1.0-20")).unwrap();
        assert_eq!(release.latest_version, "0.1.0-20");
        assert_eq!(
            release.package_name,
            "ialocal-launcher-0.1.0-20-x86_64.pkg.tar.zst"
        );
    }

    #[test]
    fn release_selection_filters_agent_tags_and_chooses_highest_stable_launcher_version() {
        let mut newer_agent_release = release_payload("0.9.0-1");
        newer_agent_release["tag_name"] = json!("v0.99.0");
        let stable_launcher = release_payload("0.1.0-21");
        let older_launcher = release_payload("0.1.0-20");
        let mut prerelease_launcher = release_payload("0.2.0-1");
        prerelease_launcher["prerelease"] = json!(true);

        let list = json!([
            newer_agent_release,
            older_launcher,
            prerelease_launcher,
            stable_launcher
        ]);
        let selected = parse_release_list(&list).unwrap();
        assert_eq!(selected.latest_version, "0.1.0-21");
    }

    #[test]
    fn rejects_unexpected_release_origins_and_missing_checksums() {
        let mut payload = release_payload("0.1.0-20");
        payload["assets"][0]["browser_download_url"] =
            json!("https://attacker.invalid/ialocal-launcher.pkg.tar.zst");
        assert!(parse_release(&payload).is_err());

        let mut payload = release_payload("0.1.0-20");
        payload["assets"].as_array_mut().unwrap().pop();
        assert!(parse_release(&payload).is_err());
    }

    #[test]
    fn checksum_must_name_the_exact_package() {
        let digest = "a".repeat(64);
        let package = "ialocal-launcher-0.1.0-20-x86_64.pkg.tar.zst";
        let entry = format!("{digest}  {package}");
        assert!(checksum_digest(&entry, package).is_some());
        assert!(checksum_digest(&entry, "another-file.pkg.tar.zst").is_none());
        assert!(
            checksum_digest("not-a-digest  package.pkg.tar.zst", "package.pkg.tar.zst").is_none()
        );
    }
}
