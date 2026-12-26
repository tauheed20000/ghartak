document.addEventListener('DOMContentLoaded', () => {
  const WHATSAPP_NUMBER = '919835080380';
  const AIRPORTS = window.GHARTAK_AIRPORTS || {};

  const form = document.getElementById('booking-form');
  if (!form) return;

  const mapsApi = window.GharTakMaps ? window.GharTakMaps.init() : null;

  const serviceInput = document.getElementById('booking-service-type');
  const tabs = document.querySelectorAll('[data-booking-tab]');
  const tripModeRow = document.getElementById('trip-mode-row');
  const airportDirRow = document.getElementById('airport-direction-row');
  const airportSelectWrap = document.getElementById('airport-select-wrap');
  const airportSelect = document.getElementById('airport-code-select');
  const airportSelectLabel = document.getElementById('airport-select-label');
  const pickupWrap = document.getElementById('pickup-search-wrap');
  const dropWrap = document.getElementById('drop-search-wrap');
  const localPackageWrap = document.getElementById('local-package-wrap');
  const specialAssistWrap = document.getElementById('special-assist-fields');
  const returnDateWrap = document.getElementById('return-date-wrap');
  const returnDateInput = document.getElementById('return-date');
  const swapBtn = document.getElementById('swap-locations');

  const pickupInput = document.getElementById('pickup-from');
  const pickupAddr = document.getElementById('pickup-address');
  const pickupLat = document.getElementById('pickup-lat');
  const pickupLng = document.getElementById('pickup-lng');
  const dropInput = document.getElementById('drop-to');
  const dropAddr = document.getElementById('drop-address');
  const dropLat = document.getElementById('drop-lat');
  const dropLng = document.getElementById('drop-lng');
  const dateInput = document.getElementById('pickup-date');
  const timeInput = document.getElementById('pickup-time');
  const whatsappLink = document.getElementById('whatsapp-direct-link');

  const submitBtn = document.getElementById('hero-search-btn');
  const submitSpinner = document.getElementById('hero-search-spinner');
  const submitLabel = document.getElementById('hero-search-label');

  function getAirportDirection() {
    const checked = document.querySelector('input[name="airport_direction"]:checked');
    return checked ? checked.value : 'to_airport';
  }

  function getTripMode() {
    const checked = document.querySelector('input[name="trip_mode"]:checked');
    return checked ? checked.value : 'one_way';
  }

  function syncAirportCoords() {
    if (!serviceInput || serviceInput.value !== 'airport' || !airportSelect) return;
    const ap = AIRPORTS[airportSelect.value];
    if (!ap) return;
    const dir = getAirportDirection();

    if (dir === 'from_airport') {
      pickupInput.value = ap.name;
      pickupAddr.value = ap.address;
      pickupLat.value = ap.lat;
      pickupLng.value = ap.lng;
    } else {
      dropInput.value = ap.name;
      dropAddr.value = ap.address;
      dropLat.value = ap.lat;
      dropLng.value = ap.lng;
    }
    if (mapsApi) mapsApi.triggerDistanceCheck();
  }

  function updateReturnDateVisibility() {
    const isLocal = serviceInput && serviceInput.value === 'local';
    const isRound = !isLocal && getTripMode() === 'round_trip';
    if (returnDateWrap) {
      if (isRound) {
        returnDateWrap.classList.remove('max-h-0', 'opacity-0');
        returnDateWrap.classList.add('max-h-28', 'opacity-100', 'pt-1');
        if (dateInput && returnDateInput && !returnDateInput.value) {
          returnDateInput.min = dateInput.value;
        }
      } else {
        returnDateWrap.classList.add('max-h-0', 'opacity-0');
        returnDateWrap.classList.remove('max-h-28', 'opacity-100', 'pt-1');
      }
    }
  }

  function applyTabLayout(tabKey) {
    if (serviceInput) serviceInput.value = tabKey;

    tabs.forEach((btn) => {
      const selected = btn.getAttribute('data-booking-tab') === tabKey;
      btn.setAttribute('aria-selected', String(selected));
      if (selected) {
        btn.classList.add('bg-white', 'text-brand-navy', 'border-t-4', 'border-t-brand-green', 'font-semibold');
        btn.classList.remove('bg-brand-light', 'text-slate-500', 'border-t-transparent');
      } else {
        btn.classList.remove('bg-white', 'text-brand-navy', 'border-t-4', 'border-t-brand-green', 'font-semibold');
        btn.classList.add('bg-brand-light', 'text-slate-500', 'border-t-4', 'border-t-transparent');
      }
    });

    // Reset visibility
    if (tripModeRow) tripModeRow.classList.toggle('hidden', tabKey === 'local');
    if (localPackageWrap) localPackageWrap.classList.toggle('hidden', tabKey !== 'local');
    if (specialAssistWrap) specialAssistWrap.classList.toggle('hidden', tabKey !== 'special_assist');
    if (airportDirRow) airportDirRow.classList.toggle('hidden', tabKey !== 'airport');
    if (swapBtn) swapBtn.classList.toggle('hidden', tabKey === 'local');

    if (tabKey === 'local') {
      if (pickupWrap) pickupWrap.classList.remove('hidden');
      if (dropWrap) dropWrap.classList.add('hidden');
      if (airportSelectWrap) airportSelectWrap.classList.add('hidden');
      if (mapsApi) mapsApi.hideDistanceStrip();
    } else if (tabKey === 'airport') {
      const dir = getAirportDirection();
      if (airportSelectWrap) airportSelectWrap.classList.remove('hidden');
      if (dir === 'from_airport') {
        if (pickupWrap) pickupWrap.classList.add('hidden');
        if (dropWrap) dropWrap.classList.remove('hidden');
        if (airportSelectLabel) airportSelectLabel.textContent = 'Pickup Airport';
        // Position airport dropdown above Drop
        pickupWrap.parentNode.insertBefore(airportSelectWrap, pickupWrap);
      } else {
        if (pickupWrap) pickupWrap.classList.remove('hidden');
        if (dropWrap) dropWrap.classList.add('hidden');
        if (airportSelectLabel) airportSelectLabel.textContent = 'Drop Airport';
        dropWrap.parentNode.insertBefore(airportSelectWrap, dropWrap);
      }
      syncAirportCoords();
    } else {
      if (pickupWrap) pickupWrap.classList.remove('hidden');
      if (dropWrap) dropWrap.classList.remove('hidden');
      if (airportSelectWrap) airportSelectWrap.classList.add('hidden');
      if (mapsApi) mapsApi.triggerDistanceCheck();
    }

    updateReturnDateVisibility();
    updateWhatsappHref();
  }

  function updateWhatsappHref() {
    if (!whatsappLink) return;
    const type = serviceInput ? serviceInput.value : 'outstation';
    const mode = getTripMode() === 'round_trip' ? 'Round Trip' : 'One Way';
    const p = (pickupInput && pickupInput.value.trim()) || 'Samastipur';
    const d = type === 'local' ? 'Local Package' : ((dropInput && dropInput.value.trim()) || 'Destination');
    const msg = `Namaste GharTak Cab! I want to book a ${type} cab (${mode}) from ${p} to ${d} on ${dateInput.value} at ${timeInput.value}.`;
    whatsappLink.href = `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(msg)}`;
  }

  tabs.forEach((btn) => {
    btn.addEventListener('click', () => applyTabLayout(btn.getAttribute('data-booking-tab')));
  });

  document.querySelectorAll('[data-select-tab]').forEach((link) => {
    link.addEventListener('click', () => {
      const t = link.getAttribute('data-select-tab');
      if (t) applyTabLayout(t);
    });
  });

  document.querySelectorAll('input[name="trip_mode"]').forEach((r) => {
    r.addEventListener('change', () => {
      updateReturnDateVisibility();
      if (mapsApi && typeof mapsApi.refreshDistanceDisplay === 'function') {
        mapsApi.refreshDistanceDisplay();
      }
      updateWhatsappHref();
    });
  });

  document.querySelectorAll('input[name="airport_direction"]').forEach((r) => {
    r.addEventListener('change', () => applyTabLayout('airport'));
  });

  if (airportSelect) {
    airportSelect.addEventListener('change', syncAirportCoords);
  }

  if (dateInput && returnDateInput) {
    dateInput.addEventListener('change', () => {
      returnDateInput.min = dateInput.value;
      if (returnDateInput.value && returnDateInput.value < dateInput.value) {
        returnDateInput.value = dateInput.value;
      }
      updateWhatsappHref();
    });
  }

  if (timeInput) timeInput.addEventListener('change', updateWhatsappHref);

  // Swap button swaps all fields & hidden coordinates
  if (swapBtn) {
    swapBtn.addEventListener('click', () => {
      if (serviceInput && serviceInput.value === 'airport') {
        const nextDir = getAirportDirection() === 'to_airport' ? 'from_airport' : 'to_airport';
        const radio = document.querySelector(`input[name="airport_direction"][value="${nextDir}"]`);
        if (radio) radio.checked = true;
        // Move non-airport side value to opposite input
        const tmpVal = pickupInput.value;
        const tmpAddr = pickupAddr.value;
        const tmpLat = pickupLat.value;
        const tmpLng = pickupLng.value;
        pickupInput.value = dropInput.value;
        pickupAddr.value = dropAddr.value;
        pickupLat.value = dropLat.value;
        pickupLng.value = dropLng.value;
        dropInput.value = tmpVal;
        dropAddr.value = tmpAddr;
        dropLat.value = tmpLat;
        dropLng.value = tmpLng;
        applyTabLayout('airport');
      } else {
        const tmpVal = pickupInput.value;
        const tmpAddr = pickupAddr.value;
        const tmpLat = pickupLat.value;
        const tmpLng = pickupLng.value;
        pickupInput.value = dropInput.value;
        pickupAddr.value = dropAddr.value;
        pickupLat.value = dropLat.value;
        pickupLng.value = dropLng.value;
        dropInput.value = tmpVal;
        dropAddr.value = tmpAddr;
        dropLat.value = tmpLat;
        dropLng.value = tmpLng;
        if (mapsApi) mapsApi.triggerDistanceCheck();
      }
      swapBtn.classList.toggle('rotate-180');
      const pClr = document.getElementById('pickup-clear-btn');
      const dClr = document.getElementById('drop-clear-btn');
      if (pClr) pClr.classList.toggle('hidden', !pickupInput.value.trim());
      if (dClr) dClr.classList.toggle('hidden', !dropInput.value.trim());
      updateWhatsappHref();
    });
  }

  // Client-side validation before submitting to /booking/select/
  function showError(id, msg) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = msg;
    el.classList.remove('hidden');
  }

  function clearError(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = '';
    el.classList.add('hidden');
  }

  form.addEventListener('submit', (e) => {
    clearError('pickup-error');
    clearError('drop-error');
    clearError('datetime-error');
    clearError('return-date-error');

    let valid = true;
    const tType = serviceInput.value;
    const tMode = getTripMode();

    if (tType === 'airport') syncAirportCoords();

    if (!pickupInput.value.trim() || !pickupLat.value || !pickupLng.value) {
      showError('pickup-error', 'Please pick a pickup location from suggestions, GPS, or "Pick on map".');
      valid = false;
    }

    if (tType !== 'local') {
      if (!dropInput.value.trim() || !dropLat.value || !dropLng.value) {
        showError('drop-error', 'Please pick a drop location from suggestions or "Pick on map".');
        valid = false;
      } else if (
        pickupLat.value &&
        dropLat.value &&
        Math.abs(parseFloat(pickupLat.value) - parseFloat(dropLat.value)) < 1e-4 &&
        Math.abs(parseFloat(pickupLng.value) - parseFloat(dropLng.value)) < 1e-4
      ) {
        showError('drop-error', 'Pickup and Drop locations cannot be the same.');
        valid = false;
      }
    }

    if (!dateInput.value || !timeInput.value) {
      showError('datetime-error', 'Please select pickup date and time.');
      valid = false;
    } else {
      const now = new Date();
      const chosen = new Date(`${dateInput.value}T${timeInput.value}:00`);
      const minSameDay = new Date(now.getTime() + 115 * 60 * 1000);
      const todayStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
      if (dateInput.value < todayStr) {
        showError('datetime-error', 'Pickup date cannot be in the past.');
        valid = false;
      } else if (dateInput.value === todayStr && chosen < minSameDay) {
        showError('datetime-error', 'Same-day pickup must be at least 2 hours from now (or call +91 98350 80380).');
        valid = false;
      }
    }

    if (tType !== 'local' && tMode === 'round_trip') {
      if (!returnDateInput.value) {
        showError('return-date-error', 'Please select a return date for Round Trip.');
        valid = false;
      } else if (returnDateInput.value < dateInput.value) {
        showError('return-date-error', 'Return date cannot be earlier than pickup date.');
        valid = false;
      }
    }

    if (!valid) {
      e.preventDefault();
      return;
    }

    if (submitBtn && submitSpinner && submitLabel) {
      submitBtn.disabled = true;
      submitSpinner.classList.remove('hidden');
      submitLabel.textContent = 'Finding Cabs...';
    }
  });

  // Restore saved state on load
  const initialState = window.GHARTAK_HERO_STATE || {};
  applyTabLayout(initialState.trip_type || 'outstation');
  if (pickupLat.value && pickupLng.value) {
    const pb = document.getElementById('pickup-status-badge');
    if (pb) {
      pb.textContent = '✓ Selected';
      pb.className = 'text-[10px] font-semibold text-brand-green-dark';
    }
  }
  if (dropLat.value && dropLng.value) {
    const db = document.getElementById('drop-status-badge');
    if (db) {
      db.textContent = '✓ Selected';
      db.className = 'text-[10px] font-semibold text-brand-green-dark';
    }
  }
});
