document.addEventListener('DOMContentLoaded', () => {
  const CHAT_ENDPOINT = '/api/chat/';
  const TOOLTIP_STORAGE_KEY = 'ghartak_saathi_tooltip_seen';

  const toggleBtn = document.getElementById('chatbot-toggle-btn');
  const launcherWrap = document.getElementById('chatbot-launcher-wrap');
  const chatWindow = document.getElementById('chatbot-window');
  const iconOpen = document.getElementById('chatbot-icon-open');
  const iconClose = document.getElementById('chatbot-icon-close');
  const minimizeBtn = document.getElementById('chatbot-minimize-btn');
  const closeBtn = document.getElementById('chatbot-close-btn');
  const tooltip = document.getElementById('chatbot-tooltip');
  const tooltipClose = document.getElementById('chatbot-tooltip-close');
  const messagesBox = document.getElementById('chatbot-messages');
  const typingEl = document.getElementById('chatbot-typing');
  const form = document.getElementById('chatbot-form');
  const input = document.getElementById('chatbot-input');
  const startOverBtn = document.getElementById('chatbot-start-over');
  const langHinglishBtn = document.getElementById('chatbot-lang-hinglish');
  const langEnglishBtn = document.getElementById('chatbot-lang-english');
  const csrfInput = document.getElementById('chatbot-csrf-token');

  if (!toggleBtn || !chatWindow || !messagesBox || !form || !input) {
    return;
  }

  let hasInitialized = false;
  let isBusy = false;

  function getCookie(name) {
    const cookies = document.cookie ? document.cookie.split(';') : [];
    for (let i = 0; i < cookies.length; i += 1) {
      const cookie = cookies[i].trim();
      if (cookie.startsWith(`${name}=`)) {
        return decodeURIComponent(cookie.substring(name.length + 1));
      }
    }
    return '';
  }

  function getCsrfToken() {
    return getCookie('csrftoken') || (csrfInput ? csrfInput.value : '');
  }

  function nowTimeLabel() {
    return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  function dismissTooltip() {
    if (tooltip) {
      tooltip.classList.add('hidden');
      tooltip.classList.remove('flex');
    }
    try {
      localStorage.setItem(TOOLTIP_STORAGE_KEY, '1');
    } catch (_) {}
  }

  // Show "Need help?" tooltip on first visit
  try {
    if (!localStorage.getItem(TOOLTIP_STORAGE_KEY) && tooltip) {
      tooltip.classList.remove('hidden');
      tooltip.classList.add('flex');
    }
  } catch (_) {}

  if (tooltipClose) {
    tooltipClose.addEventListener('click', (e) => {
      e.stopPropagation();
      dismissTooltip();
    });
  }

  function updateLanguageToggleUI(lang) {
    const isEnglish = lang === 'english';
    if (langHinglishBtn && langEnglishBtn) {
      langHinglishBtn.className = isEnglish
        ? 'px-2 py-1 rounded-md text-slate-200 hover:text-white transition-colors'
        : 'px-2 py-1 rounded-md bg-brand-green text-brand-navy transition-colors';
      langEnglishBtn.className = isEnglish
        ? 'px-2 py-1 rounded-md bg-brand-green text-brand-navy transition-colors'
        : 'px-2 py-1 rounded-md text-slate-200 hover:text-white transition-colors';
    }
    input.placeholder = isEnglish ? 'Type your question...' : 'Apna sawal likhein...';
  }

  function scrollToBottom() {
    messagesBox.scrollTop = messagesBox.scrollHeight;
  }

  function removeActiveQuickReplies() {
    messagesBox.querySelectorAll('.chatbot-quick-replies').forEach((el) => el.remove());
  }

  function appendUserBubble(text) {
    const wrapper = document.createElement('div');
    wrapper.className = 'flex flex-col items-end space-y-1';

    const bubble = document.createElement('div');
    bubble.className =
      'max-w-[82%] bg-brand-green text-white text-[13px] sm:text-sm px-3.5 py-2.5 rounded-2xl rounded-tr-sm shadow-sm whitespace-pre-line break-words';
    bubble.textContent = text;

    const time = document.createElement('span');
    time.className = 'text-[10px] text-slate-400 pr-1';
    time.textContent = nowTimeLabel();

    wrapper.appendChild(bubble);
    wrapper.appendChild(time);
    messagesBox.appendChild(wrapper);
    scrollToBottom();
  }

  function appendBotBubble(data) {
    removeActiveQuickReplies();

    const wrapper = document.createElement('div');
    wrapper.className = 'flex flex-col items-start space-y-1.5';

    const bubble = document.createElement('div');
    bubble.className =
      'max-w-[88%] bg-slate-200/80 text-brand-ink text-[13px] sm:text-sm px-3.5 py-2.5 rounded-2xl rounded-tl-sm shadow-sm whitespace-pre-line break-words leading-relaxed';
    bubble.textContent = data.reply || '';

    const time = document.createElement('span');
    time.className = 'text-[10px] text-slate-400 pl-1';
    time.textContent = data.timestamp || nowTimeLabel();

    wrapper.appendChild(bubble);
    wrapper.appendChild(time);

    // External link action buttons (Confirm on WhatsApp, Call Now, etc.)
    if (Array.isArray(data.actions) && data.actions.length > 0) {
      const actionsRow = document.createElement('div');
      actionsRow.className = 'flex flex-wrap gap-2 pt-1 max-w-[92%]';
      data.actions.forEach((act) => {
        const a = document.createElement('a');
        a.href = act.url;
        if (act.url && act.url.startsWith('http')) {
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
        }
        const styleClass =
          act.style === 'whatsapp'
            ? 'bg-[#25D366] hover:bg-[#1ebe5d] text-white'
            : 'bg-brand-navy hover:bg-brand-navy-dark text-white';
        a.className = `inline-flex items-center gap-1.5 text-xs font-bold px-3.5 py-2 rounded-xl shadow-sm transition-colors ${styleClass}`;
        a.textContent = act.label;
        actionsRow.appendChild(a);
      });
      wrapper.appendChild(actionsRow);
    }

    // Quick-reply chips
    if (Array.isArray(data.quick_replies) && data.quick_replies.length > 0) {
      const qrRow = document.createElement('div');
      qrRow.className = 'chatbot-quick-replies flex flex-wrap gap-1.5 pt-1 max-w-[95%]';
      data.quick_replies.forEach((qr) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className =
          'text-xs font-semibold bg-white hover:bg-brand-navy hover:text-white text-brand-navy border border-brand-navy/20 px-3 py-1.5 rounded-full shadow-sm transition-colors text-left';
        btn.textContent = qr.label;
        btn.addEventListener('click', () => {
          sendMessage(qr.value, qr.label);
        });
        qrRow.appendChild(btn);
      });
      wrapper.appendChild(qrRow);
    }

    messagesBox.appendChild(wrapper);
    scrollToBottom();
  }

  function setTyping(visible) {
    if (!typingEl) return;
    typingEl.classList.toggle('hidden', !visible);
    scrollToBottom();
  }

  async function callChatApi(payloadMessage) {
    const resp = await fetch(CHAT_ENDPOINT, {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': getCsrfToken(),
      },
      body: JSON.stringify({ message: payloadMessage }),
    });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    return resp.json();
  }

  async function sendMessage(payloadMessage, displayText = null) {
    if (isBusy) return;
    const textToSend = (payloadMessage || '').trim();
    if (!textToSend) return;

    const isInternal = textToSend === '__init__' || textToSend.startsWith('__lang_');
    if (!isInternal) {
      appendUserBubble(displayText || textToSend);
    }

    isBusy = true;
    setTyping(true);

    try {
      const data = await callChatApi(textToSend);
      setTyping(false);
      if (data.lang) {
        updateLanguageToggleUI(data.lang);
      }
      appendBotBubble(data);
    } catch (_) {
      setTyping(false);
      appendBotBubble({
        reply: 'Network issue aa gaya hai. Kripya +91 98350 80380 par call ya WhatsApp karein.',
        actions: [
          { label: '📞 Call Now', url: 'tel:+919835080380', style: 'call' },
          { label: '💬 WhatsApp', url: 'https://wa.me/919835080380', style: 'whatsapp' },
        ],
      });
    } finally {
      isBusy = false;
    }
  }

  function openChat() {
    dismissTooltip();
    chatWindow.classList.remove('hidden');
    toggleBtn.setAttribute('aria-expanded', 'true');
    if (launcherWrap) launcherWrap.classList.add('sm:flex', 'hidden');
    if (iconOpen && iconClose) {
      iconOpen.classList.add('hidden');
      iconClose.classList.remove('hidden');
    }

    if (!hasInitialized) {
      hasInitialized = true;
      sendMessage('__init__');
    }
    setTimeout(() => input.focus(), 120);
  }

  function closeChat() {
    chatWindow.classList.add('hidden');
    toggleBtn.setAttribute('aria-expanded', 'false');
    if (launcherWrap) launcherWrap.classList.remove('hidden');
    if (iconOpen && iconClose) {
      iconOpen.classList.remove('hidden');
      iconClose.classList.add('hidden');
    }
  }

  toggleBtn.addEventListener('click', () => {
    const isHidden = chatWindow.classList.contains('hidden');
    if (isHidden) {
      openChat();
    } else {
      closeChat();
    }
  });

  if (minimizeBtn) minimizeBtn.addEventListener('click', closeChat);
  if (closeBtn) closeBtn.addEventListener('click', closeChat);

  if (startOverBtn) {
    startOverBtn.addEventListener('click', () => {
      messagesBox.innerHTML = '';
      sendMessage('Start over', 'Start over');
    });
  }

  if (langHinglishBtn) {
    langHinglishBtn.addEventListener('click', () => sendMessage('__lang_hinglish__'));
  }
  if (langEnglishBtn) {
    langEnglishBtn.addEventListener('click', () => sendMessage('__lang_english__'));
  }

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const val = input.value.trim();
    if (!val || isBusy) return;
    input.value = '';
    sendMessage(val);
  });
});
