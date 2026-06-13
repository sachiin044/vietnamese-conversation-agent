/**
 * app.js — Vietnamese Phone-Call Chatbot Frontend
 * Upgraded with premium dashboard indicators, dynamic memory visualization,
 * and ambient neon waveform bindings.
 */

'use strict';

const API_BASE = '';

// State
let senderId = null;
let isRecording = false;
let mediaRecorder = null;
let audioChunks = [];
let isMuted = false;
let callStartTime = null;
let timerInterval = null;
let currentAudio = null;
let turnCount = 0;

// DOM references
const conversationWindow = document.getElementById('conversationWindow');
const emptyState         = document.getElementById('emptyState');
const typingIndicator    = document.getElementById('typingIndicator');
const callStatus         = document.getElementById('callStatus');
const callTimer          = document.getElementById('callTimer');
const textInput          = document.getElementById('textInput');
const sendBtn            = document.getElementById('sendBtn');
const micBtn             = document.getElementById('micBtn');
const muteBtn            = document.getElementById('muteBtn');
const clearBtn           = document.getElementById('clearBtn');
const recordingOverlay   = document.getElementById('recordingOverlay');
const toastContainer     = document.getElementById('toastContainer');
const ambientWave        = document.getElementById('ambientWave');

// Initialization
async function init() {
  setupEventListeners();
  await startSession();
}

async function startSession() {
  updateCallStatus('Đang kết nối...', 'connecting');

  try {
    const formData = new FormData();
    const res = await fetch(`${API_BASE}/session/start`, {
      method: 'POST',
      body: formData,
    });

    if (!res.ok) throw new Error(`HTTP ${res.status}`);

    const data = await res.json();
    senderId = data.sender_id;
    const greeting = data.greeting;

    startCallTimer();
    await sleep(600);
    updateCallStatus('Đang gọi ✓', 'active');

    removeEmptyState();
    addBotMessage(greeting);

  } catch (err) {
    console.error('Session start failed:', err);
    updateCallStatus('Đứt kết nối ✕', 'error');
    senderId = generateId();
    removeEmptyState();
    addBotMessage('Xin chào! Tôi có thể giúp gì cho bạn hôm nay?');
    startCallTimer();
    showToast('Kết nối dự phòng trực tiếp đã sẵn sàng.', 'info');
  }
}

// Event Listeners
function setupEventListeners() {
  sendBtn.addEventListener('click', handleTextSend);

  textInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleTextSend();
    }
  });

  textInput.addEventListener('input', () => {
    textInput.style.height = 'auto';
    textInput.style.height = Math.min(textInput.scrollHeight, 120) + 'px';
  });

  // Hold to talk support (Desktop + Mobile)
  micBtn.addEventListener('mousedown',  startRecording);
  micBtn.addEventListener('touchstart', startRecording, { passive: true });
  micBtn.addEventListener('mouseup',    stopRecording);
  micBtn.addEventListener('touchend',   stopRecording);
  micBtn.addEventListener('mouseleave', stopRecordingIfActive);

  muteBtn.addEventListener('click', toggleMute);
  clearBtn.addEventListener('click', clearConversation);
}

// Text Chat
async function handleTextSend() {
  const text = textInput.value.trim();
  if (!text) return;

  textInput.value = '';
  textInput.style.height = 'auto';
  addUserMessage(text);
  showTyping();

  try {
    const response = await sendTextMessage(text);
    hideTyping();
    addBotMessage(response);

    if (!isMuted) {
      await playTTS(response);
    }
  } catch (err) {
    hideTyping();
    console.error('Chat error:', err);
    addBotMessage('Xin lỗi, đã xảy ra lỗi khi trao đổi. Vui lòng thử lại.');
    showToast('Lỗi gửi tin nhắn', 'error');
  }
}

async function sendTextMessage(text) {
  const res = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sender_id: senderId, message: text }),
  });

  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const data = await res.json();
  
  // Update AI Memory details in UI
  updateMemoryUI(data.user_name, data.user_location);

  return data.response;
}

// Voice Recording
async function startRecording(e) {
  if (e) e.preventDefault();
  if (isRecording) return;

  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (err) {
    showToast('Không truy cập được micro. Cần cấp quyền.', 'error');
    return;
  }

  isRecording = true;
  audioChunks = [];
  micBtn.classList.add('recording');
  recordingOverlay.classList.add('visible');
  recordingOverlay.setAttribute('aria-hidden', 'false');
  setAmbientWave(true);

  const mimeType = getSupportedMimeType();
  mediaRecorder = new MediaRecorder(stream, mimeType ? { mimeType } : {});

  mediaRecorder.ondataavailable = (e) => {
    if (e.data.size > 0) audioChunks.push(e.data);
  };

  mediaRecorder.onstop = async () => {
    stream.getTracks().forEach(t => t.stop());
    const audioBlob = new Blob(audioChunks, { type: mimeType || 'audio/webm' });
    await handleVoiceMessage(audioBlob);
  };

  mediaRecorder.start(100);
}

function stopRecording(e) {
  if (!isRecording || !mediaRecorder) return;
  if (e) e.preventDefault();

  isRecording = false;
  micBtn.classList.remove('recording');
  recordingOverlay.classList.remove('visible');
  recordingOverlay.setAttribute('aria-hidden', 'true');
  setAmbientWave(false);
  mediaRecorder.stop();
}

function stopRecordingIfActive(e) {
  if (isRecording) stopRecording(e);
}

async function handleVoiceMessage(audioBlob) {
  if (audioBlob.size < 500) {
    showToast('Ghi âm quá ngắn. Hãy giữ mic lâu hơn.', 'error');
    return;
  }

  showTyping();

  try {
    const formData = new FormData();
    const ext = getExtFromMimeType(audioBlob.type);
    formData.append('audio', audioBlob, `recording.${ext}`);
    formData.append('sender_id', senderId);

    const res = await fetch(`${API_BASE}/voice`, {
      method: 'POST',
      body: formData,
    });

    hideTyping();

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }

    // Decode hex metadata headers
    const transcriptHex   = res.headers.get('X-Transcript') || '';
    const responseTextHex = res.headers.get('X-Response-Text') || '';
    const userNameHex     = res.headers.get('X-User-Name') || '';
    const userLocationHex = res.headers.get('X-User-Location') || '';

    const transcript   = hexToUtf8(transcriptHex)   || '(Không nhận diện được)';
    const responseText = hexToUtf8(responseTextHex) || '';
    const userName     = hexToUtf8(userNameHex)     || null;
    const userLocation = hexToUtf8(userLocationHex) || null;

    addUserMessage(transcript, true);
    updateMemoryUI(userName, userLocation);

    const audioResponseBlob = await res.blob();
    const audioUrl = URL.createObjectURL(audioResponseBlob);

    addBotMessage(responseText, audioUrl);

    if (!isMuted) {
      await playAudioUrl(audioUrl);
    }

  } catch (err) {
    hideTyping();
    console.error('Voice call error:', err);
    addBotMessage('Tôi chưa nghe rõ. Vui lòng nói lại hoặc nhắn tin nhé.');
    showToast(`Lỗi xử lý nói: ${err.message}`, 'error');
  }
}

// TTS Playback
async function playTTS(text) {
  try {
    const url = `${API_BASE}/tts?text=${encodeURIComponent(text)}`;
    await playAudioUrl(url);
  } catch (err) {
    console.warn('TTS voice failed:', err);
  }
}

async function playAudioUrl(url) {
  if (currentAudio) {
    currentAudio.pause();
    currentAudio.src = '';
    currentAudio = null;
  }

  setAmbientWave(true);

  return new Promise((resolve) => {
    const audio = new Audio(url);
    currentAudio = audio;
    audio.onended  = () => { currentAudio = null; setAmbientWave(false); resolve(); };
    audio.onerror  = () => { currentAudio = null; setAmbientWave(false); resolve(); };
    audio.play().catch(() => { setAmbientWave(false); resolve(); });
  });
}

// UI Operations
function addBotMessage(text, audioUrl = null) {
  if (!text) return;
  const messageEl = createMessageEl('bot', text, audioUrl);
  conversationWindow.appendChild(messageEl);
  scrollToBottom();
}

function addUserMessage(text, isVoice = false) {
  if (!text) return;
  const label = isVoice ? `🎙️ ${text}` : text;
  const messageEl = createMessageEl('user', label);
  conversationWindow.appendChild(messageEl);
  scrollToBottom();
}

function createMessageEl(role, text, audioUrl = null) {
  const wrapper = document.createElement('div');
  wrapper.className = `message ${role}`;

  const avatar = document.createElement('div');
  avatar.className = 'message-avatar';
  avatar.setAttribute('aria-hidden', 'true');
  avatar.textContent = role === 'bot' ? '🤖' : '👤';

  const content = document.createElement('div');
  content.className = 'message-content';

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.textContent = text;

  content.appendChild(bubble);

  if (audioUrl) {
    const playBtn = document.createElement('button');
    playBtn.className = 'play-audio-btn';
    playBtn.setAttribute('aria-label', 'Phát lại cuộc thoại');
    playBtn.innerHTML = `
      <svg viewBox="0 0 24 24" fill="currentColor">
        <path fill-rule="evenodd" d="M4.5 5.653c0-1.426 1.529-2.33 2.779-1.643l11.54 6.348c1.295.712 1.295 2.573 0 3.285L7.28 19.991c-1.25.687-2.779-.217-2.779-1.643V5.653z" clip-rule="evenodd" />
      </svg>
      Phát lại
    `;
    playBtn.addEventListener('click', () => playAudioUrl(audioUrl));
    content.appendChild(playBtn);
  }

  const time = document.createElement('div');
  time.className = 'message-time';
  time.textContent = getCurrentTime();
  content.appendChild(time);

  wrapper.appendChild(avatar);
  wrapper.appendChild(content);
  return wrapper;
}

function removeEmptyState() {
  if (emptyState && emptyState.parentNode) {
    emptyState.remove();
  }
}

function scrollToBottom() {
  requestAnimationFrame(() => {
    conversationWindow.scrollTop = conversationWindow.scrollHeight;
  });
}

function showTyping() {
  typingIndicator.classList.add('visible');
  typingIndicator.setAttribute('aria-hidden', 'false');
  scrollToBottom();
}

function hideTyping() {
  typingIndicator.classList.remove('visible');
  typingIndicator.setAttribute('aria-hidden', 'true');
}

function updateCallStatus(text, state = 'active') {
  if (callStatus) callStatus.textContent = text;
  const statusPulse = document.getElementById('statusPulse');
  if (statusPulse) {
    statusPulse.className = 'status-pulse';
    if (state === 'active') {
      statusPulse.classList.add('active');
    } else if (state === 'error') {
      statusPulse.classList.add('error');
    }
  }
}

function startCallTimer() {
  clearInterval(timerInterval);
  callStartTime = Date.now();
  timerInterval = setInterval(() => {
    const elapsed = Math.floor((Date.now() - callStartTime) / 1000);
    const m = String(Math.floor(elapsed / 60)).padStart(2, '0');
    const s = String(elapsed % 60).padStart(2, '0');
    callTimer.textContent = `${m}:${s}`;
  }, 1000);
}

function updateMemoryUI(name, location) {
  turnCount++;
  const memTurns = document.getElementById('memTurns');
  if (memTurns) memTurns.textContent = turnCount;

  const memName = document.getElementById('memName');
  const memNameItem = document.getElementById('memNameItem');
  if (name && name.trim() && memName && memName.textContent !== name) {
    memName.textContent = name;
    if (memNameItem) {
      memNameItem.classList.add('discovered');
    }
  }

  const memLoc = document.getElementById('memLoc');
  const memLocItem = document.getElementById('memLocItem');
  if (location && location.trim() && memLoc && memLoc.textContent !== location) {
    memLoc.textContent = location;
    if (memLocItem) {
      memLocItem.classList.add('discovered');
    }
  }
}

function setAmbientWave(active) {
  if (ambientWave) {
    if (active) {
      ambientWave.classList.add('active');
    } else {
      ambientWave.classList.remove('active');
    }
  }
}

function toggleMute() {
  isMuted = !isMuted;
  muteBtn.classList.toggle('active', isMuted);
  const muteBtnText = document.getElementById('muteBtnText');
  if (muteBtnText) {
    muteBtnText.textContent = isMuted ? 'Bật tiếng' : 'Nghe máy';
  }

  const iconUnmuted = muteBtn.querySelector('.icon-unmuted');
  const iconMuted   = muteBtn.querySelector('.icon-muted');
  if (iconUnmuted) iconUnmuted.classList.toggle('hidden', isMuted);
  if (iconMuted) iconMuted.classList.toggle('hidden', !isMuted);

  if (isMuted && currentAudio) {
    currentAudio.pause();
    currentAudio = null;
    setAmbientWave(false);
  }

  showToast(isMuted ? '🔇 Đã tắt tiếng' : '🔊 Đã bật tiếng', 'success');
}

function clearConversation() {
  // Clear HTML chat window
  const messages = conversationWindow.querySelectorAll('.message');
  messages.forEach(el => {
    el.style.opacity = '0';
    el.style.transform = 'scale(0.9)';
    el.style.transition = 'all 200ms ease';
    setTimeout(() => el.remove(), 200);
  });

  if (currentAudio) {
    currentAudio.pause();
    currentAudio = null;
    setAmbientWave(false);
  }

  // Clear memory statistics card
  turnCount = 0;
  const memTurns = document.getElementById('memTurns');
  if (memTurns) memTurns.textContent = 0;
  
  const memName = document.getElementById('memName');
  if (memName) memName.textContent = 'Chưa biết';
  
  const memLoc = document.getElementById('memLoc');
  if (memLoc) memLoc.textContent = 'Chưa biết';
  
  const memNameItem = document.getElementById('memNameItem');
  if (memNameItem) memNameItem.classList.remove('discovered');
  
  const memLocItem = document.getElementById('memLocItem');
  if (memLocItem) memLocItem.classList.remove('discovered');

  // Insert reset empty state
  setTimeout(() => {
    const newEmpty = document.createElement('div');
    newEmpty.className = 'empty-state';
    newEmpty.id = 'emptyState';
    newEmpty.innerHTML = `
      <div class="waveform" aria-hidden="true">
        <span></span><span></span><span></span><span></span><span></span>
      </div>
      <p>Đang chuẩn bị cuộc gọi mới...</p>
    `;
    conversationWindow.appendChild(newEmpty);

    // Call start session
    setTimeout(() => startSession(), 800);
  }, 300);

  clearInterval(timerInterval);
  callTimer.textContent = '00:00';
  senderId = null;
}

// Toasts
function showToast(message, type = 'info') {
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.textContent = message;
  toastContainer.appendChild(toast);

  setTimeout(() => {
    toast.style.transition = 'opacity 0.3s ease';
    toast.style.opacity = '0';
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

// Utilities
function generateId() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = Math.random() * 16 | 0;
    return (c === 'x' ? r : (r & 0x3 | 0x8)).toString(16);
  });
}

function getCurrentTime() {
  return new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
}

function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

function getSupportedMimeType() {
  const types = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/mp4',
  ];
  for (const type of types) {
    if (MediaRecorder.isTypeSupported(type)) return type;
  }
  return '';
}

function getExtFromMimeType(mimeType) {
  if (mimeType.includes('webm')) return 'webm';
  if (mimeType.includes('ogg'))  return 'ogg';
  if (mimeType.includes('mp4'))  return 'mp4';
  return 'webm';
}

function hexToUtf8(hex) {
  if (!hex) return '';
  try {
    const bytes = new Uint8Array(hex.match(/.{1,2}/g).map(b => parseInt(b, 16)));
    return new TextDecoder('utf-8').decode(bytes);
  } catch {
    return hex;
  }
}

document.addEventListener('DOMContentLoaded', init);
