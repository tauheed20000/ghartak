document.addEventListener('DOMContentLoaded', () => {
  const WHATSAPP_NUMBER = '919835080380';

  // Mobile Menu Toggle
  const menuToggle = document.getElementById('mobile-menu-toggle');
  const mobileMenu = document.getElementById('mobile-menu');
  const iconOpen = document.getElementById('menu-icon-open');
  const iconClose = document.getElementById('menu-icon-close');

  if (menuToggle && mobileMenu) {
    menuToggle.addEventListener('click', () => {
      const isHidden = mobileMenu.classList.toggle('hidden');
      menuToggle.setAttribute('aria-expanded', String(!isHidden));
      if (iconOpen && iconClose) {
        iconOpen.classList.toggle('hidden', !isHidden);
        iconClose.classList.toggle('hidden', isHidden);
      }
    });

    mobileMenu.querySelectorAll('.mobile-nav-link').forEach((link) => {
      link.addEventListener('click', () => {
        mobileMenu.classList.add('hidden');
        menuToggle.setAttribute('aria-expanded', 'false');
        if (iconOpen && iconClose) {
          iconOpen.classList.remove('hidden');
          iconClose.classList.add('hidden');
        }
      });
    });
  }

  // Hero Booking Widget State & Elements
  const bookingTabs = document.querySelectorAll('[data-booking-tab]');
  const serviceInput = document.getElementById('booking-service-type');
  const pickupInput = document.getElementById('pickup-from');
  const dropInput = document.getElementById('drop-to');
  const dateInput = document.getElementById('pickup-date');
  const timeInput = document.getElementById('pickup-time');
  const swapBtn = document.getElementById('swap-locations');
  const whatsappDirectLink = document.getElementById('whatsapp-direct-link');

  const tabDefaults = {
    outstation: {
      label: 'Outstation',
      pickupPlaceholder: 'Maheshpati, Ujiarpur',
      dropPlaceholder: 'Patna / Darbhanga / Deoghar',
      defaultDrop: 'Patna Airport',
    },
    local: {
      label: 'Local Rental',
      pickupPlaceholder: 'Station Road, Samastipur',
      dropPlaceholder: 'Local 4 Hr / 8 Hr Package',
      defaultDrop: 'Samastipur Local (8 Hrs)',
    },
    airport: {
      label: 'Airport Transfer',
      pickupPlaceholder: 'Maheshpati, Samastipur',
      dropPlaceholder: 'Patna Airport (PAT) / Darbhanga (DBR)',
      defaultDrop: 'Patna Airport',
    },
    special_assist: {
      label: 'Special Assist',
      pickupPlaceholder: 'Home Pickup Address, Samastipur',
      dropPlaceholder: 'Patna AIIMS / PMCH / Hospital',
      defaultDrop: 'Patna',
    },
  };

  function buildWhatsappUrl(customMessage) {
    return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(customMessage)}`;
  }

  function currentBookingMessage() {
    const serviceKey = serviceInput ? serviceInput.value : 'outstation';
    const serviceLabel = (tabDefaults[serviceKey] && tabDefaults[serviceKey].label) || 'Cab Booking';
    const tripRadio = document.querySelector('input[name="trip_mode"]:checked');
    const tripMode = tripRadio && tripRadio.value === 'round_trip' ? 'Round Trip' : 'One Way';
    const pickup = (pickupInput && pickupInput.value.trim()) || 'Samastipur';
    const drop = (dropInput && dropInput.value.trim()) || 'Patna';
    const dateVal = (dateInput && dateInput.value) || 'Upcoming';
    const timeVal = (timeInput && timeInput.value) || '06:30';

    return (
      `Namaste GharTak Cab! I want to book a ${serviceLabel} (${tripMode}).\n` +
      `Pickup: ${pickup}\n` +
      `Drop: ${drop}\n` +
      `Date: ${dateVal} | Time: ${timeVal}`
    );
  }

  function updateDirectWhatsappHref() {
    if (whatsappDirectLink) {
      whatsappDirectLink.href = buildWhatsappUrl(currentBookingMessage());
    }
  }

  function activateTab(tabKey) {
    const config = tabDefaults[tabKey] || tabDefaults.outstation;
    if (serviceInput) serviceInput.value = tabKey;

    bookingTabs.forEach((btn) => {
      const isSelected = btn.getAttribute('data-booking-tab') === tabKey;
      btn.setAttribute('aria-selected', String(isSelected));
      if (isSelected) {
        btn.classList.add('bg-white', 'text-brand-navy', 'border-t-4', 'border-t-brand-green', 'font-semibold');
        btn.classList.remove('bg-brand-light', 'text-slate-500', 'border-t-transparent');
      } else {
        btn.classList.remove('bg-white', 'text-brand-navy', 'border-t-4', 'border-t-brand-green', 'font-semibold');
        btn.classList.add('bg-brand-light', 'text-slate-500', 'border-t-4', 'border-t-transparent');
      }
    });

    if (pickupInput) pickupInput.placeholder = config.pickupPlaceholder;
    if (dropInput) {
      dropInput.placeholder = config.dropPlaceholder;
      dropInput.value = config.defaultDrop;
    }
    updateDirectWhatsappHref();
  }

  bookingTabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      activateTab(tab.getAttribute('data-booking-tab'));
    });
  });

  // Header/section links that also switch booking tab when on homepage
  document.querySelectorAll('[data-select-tab]').forEach((link) => {
    link.addEventListener('click', () => {
      const targetTab = link.getAttribute('data-select-tab');
      if (targetTab && serviceInput) activateTab(targetTab);
    });
  });

  // Swap Pickup and Drop
  if (swapBtn && pickupInput && dropInput) {
    swapBtn.addEventListener('click', () => {
      const temp = pickupInput.value;
      pickupInput.value = dropInput.value;
      dropInput.value = temp;
      swapBtn.classList.toggle('rotate-180');
      updateDirectWhatsappHref();
    });
  }

  // Update WhatsApp link live on input change
  [pickupInput, dropInput, dateInput, timeInput].forEach((el) => {
    if (el) el.addEventListener('input', updateDirectWhatsappHref);
  });
  document.querySelectorAll('input[name="trip_mode"]').forEach((radio) => {
    radio.addEventListener('change', updateDirectWhatsappHref);
  });

  // Coming-soon fleet "Notify" buttons
  document.querySelectorAll('[data-book-vehicle]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const vehicleName = btn.getAttribute('data-book-vehicle');
      const msg = `Namaste GharTak Cab! Please notify me when ${vehicleName} becomes available for booking in Samastipur.`;
      window.open(buildWhatsappUrl(msg), '_blank', 'noopener,noreferrer');
    });
  });

  // Footer Policy Modal
  const policyModal = document.getElementById('policy-modal');
  const policyTitle = document.getElementById('policy-modal-title');
  const policyBody = document.getElementById('policy-modal-body');
  const policyClose = document.getElementById('policy-modal-close');
  const policyOk = document.getElementById('policy-modal-ok');

  const policyContent = {
    privacy: {
      title: 'Privacy Policy',
      body: 'GharTak Cab respects your family privacy. Pickup addresses, phone numbers, and trip schedules are used solely to dispatch your verified driver and share live ride updates on WhatsApp.',
    },
    terms: {
      title: 'Terms of Service',
      body: 'All per-km fares include AC usage. Toll charges, state entry tax, and airport/hospital parking fees are billed transparently as actuals with receipts shared upfront.',
    },
    cancellation: {
      title: 'Cancellation Policy',
      body: 'Free rescheduling or cancellation up to 3 hours before scheduled pickup time. For urgent changes, call our 24×7 Samastipur desk at +91 98350 80380.',
    },
  };

  function closePolicyModal() {
    if (policyModal) policyModal.classList.add('hidden');
  }

  document.querySelectorAll('[data-policy]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const key = btn.getAttribute('data-policy');
      const data = policyContent[key];
      if (data && policyModal && policyTitle && policyBody) {
        policyTitle.textContent = data.title;
        policyBody.textContent = data.body;
        policyModal.classList.remove('hidden');
      }
    });
  });

  if (policyClose) policyClose.addEventListener('click', closePolicyModal);
  if (policyOk) policyOk.addEventListener('click', closePolicyModal);
  if (policyModal) {
    policyModal.addEventListener('click', (e) => {
      if (e.target === policyModal) closePolicyModal();
    });
  }

  updateDirectWhatsappHref();
});
