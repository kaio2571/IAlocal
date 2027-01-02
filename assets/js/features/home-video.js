// Vídeo de apresentação da página inicial: início sem som e controle de áudio.
function setupHomeIntroVideo(){
  const video = document.getElementById("homeIntroVideo");
  const startButton = document.getElementById("homeIntroVideoStart");
  const soundButton = document.getElementById("homeIntroVideoSound");
  const soundLabel = document.getElementById("homeIntroVideoSoundLabel");
  if (!video || !startButton || !soundButton || !soundLabel) return;

  let playbackStarted = false;
  let playbackFinished = false;
  let loadFailed = false;

  const updateSoundControl = () => {
    const isMuted = video.muted;
    soundButton.setAttribute("aria-pressed", String(!isMuted));
    soundButton.setAttribute("aria-label", isMuted ? "Ativar som" : "Silenciar");
    soundLabel.textContent = isMuted ? "Ativar som" : "Silenciar";
    soundButton.querySelector(".home-video-sound-icon").textContent = isMuted ? "◖" : "◗";
  };

  const showStartFallback = () => {
    if (playbackFinished || loadFailed) return;
    startButton.hidden = false;
    soundButton.hidden = true;
  };

  const markPlaying = () => {
    playbackStarted = true;
    startButton.hidden = true;
    soundButton.hidden = false;
    updateSoundControl();
  };

  const startAutomatically = async () => {
    if (playbackStarted || playbackFinished || loadFailed) return;

    // Muted autoplay is permitted by normal browser autoplay policies.
    video.muted = true;
    video.defaultMuted = true;
    video.volume = 1;

    try {
      const result = video.play();
      if (result && typeof result.then === "function") await result;
      markPlaying();
    } catch {
      // Only show a start button if the browser blocks even muted autoplay.
      showStartFallback();
    }
  };

  startButton.addEventListener("click", async () => {
    if (playbackFinished || loadFailed) return;

    // A real click is allowed to start the video with sound.
    video.muted = false;
    video.defaultMuted = false;
    video.volume = 1;

    try {
      const result = video.play();
      if (result && typeof result.then === "function") await result;
      markPlaying();
    } catch {
      video.muted = true;
      video.defaultMuted = true;
      try {
        const result = video.play();
        if (result && typeof result.then === "function") await result;
        markPlaying();
      } catch {
        showStartFallback();
      }
    }
  });

  soundButton.addEventListener("click", () => {
    if (playbackFinished || loadFailed) return;
    video.muted = !video.muted;
    updateSoundControl();
  });

  video.addEventListener("playing", markPlaying);
  video.addEventListener("ended", () => {
    playbackFinished = true;
    video.pause();
    startButton.hidden = true;
    soundButton.hidden = true;
  });
  video.addEventListener("error", () => {
    loadFailed = true;
    startButton.textContent = "Vídeo indisponível";
    startButton.disabled = true;
    startButton.hidden = false;
    soundButton.hidden = true;
  });

  startAutomatically();
}
setupHomeIntroVideo();
