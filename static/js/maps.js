(function () {
  const SAMASTIPUR_COORDS = [25.86, 85.78];

  function createDebounced(fn, delayMs) {
    let timer = null;
    return function (...args) {
      clearTimeout(timer);
      timer = setTimeout(() => fn.apply(this, args), delayMs);
    };
  }

  function buildHighlightedTitle(titleText, queryText) {
    const span = document.createElement('span');
    span.className = 'block text-xs sm:text-sm text-brand-navy truncate';

    const q = (queryText || '').trim();
    if (!q || q.length < 2) {
      span.classList.add('font-semibold');
      span.textContent = titleText;
      return span;
    }

    const idx = titleText.toLowerCase().indexOf(q.toLowerCase());
    if (idx === -1) {
      span.classList.add('font-semibold');
      span.textContent = titleText;
      return span;
    }

    const before = document.createTextNode(titleText.slice(0, idx));
    const match = document.createElement('strong');
    match.className = 'font-bold text-brand-navy';
    match.textContent = titleText.slice(idx, idx + q.length);
    const after = document.createTextNode(titleText.slice(idx + q.length));

    span.appendChild(before);
    span.appendChild(match);
    span.appendChild(after);
    return span;
  }

  window.GharTakMaps = {
    init(onDistanceUpdate) {
      const pickupInput = document.getElementById('pickup-from');
      const pickupAddr = document.getElementById('pickup-address');
      const pickupLat = document.getElementById('pickup-lat');
      const pickupLng = document.getElementById('pickup-lng');
      const pickupList = document.getElementById('pickup-suggestions');
      const pickupBadge = document.getElementById('pickup-status-badge');
      const pickupClearBtn = document.getElementById('pickup-clear-btn');

      const dropInput = document.getElementById('drop-to');
      const dropAddr = document.getElementById('drop-address');
      const dropLat = document.getElementById('drop-lat');
      const dropLng = document.getElementById('drop-lng');
      const dropList = document.getElementById('drop-suggestions');
      const dropBadge = document.getElementById('drop-status-badge');
      const dropClearBtn = document.getElementById('drop-clear-btn');

      const gpsBtn = document.getElementById('use-current-location');
      const distStrip = document.getElementById('distance-strip');
      const distSpinner = document.getElementById('distance-spinner');
      const distText = document.getElementById('distance-text');

      if (!pickupInput || !dropInput) return;

      function syncClearBtn(side) {
        const isPickup = side === 'pickup';
        const inp = isPickup ? pickupInput : dropInput;
        const btn = isPickup ? pickupClearBtn : dropClearBtn;
        if (btn) btn.classList.toggle('hidden', !inp.value.trim());
      }

      function setPoint(side, item) {
        const isPickup = side === 'pickup';
        const inp = isPickup ? pickupInput : dropInput;
        const addr = isPickup ? pickupAddr : dropAddr;
        const lat = isPickup ? pickupLat : dropLat;
        const lng = isPickup ? pickupLng : dropLng;
        const badge = isPickup ? pickupBadge : dropBadge;
        const err = document.getElementById(isPickup ? 'pickup-error' : 'drop-error');

        inp.value = item.name || item.display_name || '';
        addr.value = item.address || '';
        lat.value = item.lat != null ? String(item.lat) : '';
        lng.value = item.lng != null ? String(item.lng) : '';

        if (badge) {
          badge.textContent = item.lat ? '✓ Selected' : '';
          badge.className = item.lat ? 'text-[10px] font-semibold text-brand-green-dark' : 'text-[10px] font-medium text-slate-400';
        }
        if (err) err.classList.add('hidden');
        syncClearBtn(side);
        triggerDistanceCheck();
      }

      function clearPointCoords(side) {
        const isPickup = side === 'pickup';
        const addr = isPickup ? pickupAddr : dropAddr;
        const lat = isPickup ? pickupLat : dropLat;
        const lng = isPickup ? pickupLng : dropLng;
        const badge = isPickup ? pickupBadge : dropBadge;
        addr.value = '';
        lat.value = '';
        lng.value = '';
        if (badge) badge.textContent = '';
        syncClearBtn(side);
        hideDistanceStrip();
      }

      function hideDistanceStrip() {
        lastDistance = null;
        if (distStrip) distStrip.classList.add('hidden');
      }

      async function triggerDistanceCheck() {
        const serviceType = document.getElementById('booking-service-type');
        if (serviceType && serviceType.value === 'local') {
          hideDistanceStrip();
          return;
        }
        const oLat = pickupLat.value;
        const oLng = pickupLng.value;
        const dLat = dropLat.value;
        const dLng = dropLng.value;
        if (!oLat || !oLng || !dLat || !dLng) {
          hideDistanceStrip();
          return;
        }

        if (distStrip && distSpinner && distText) {
          distStrip.classList.remove('hidden');
          distSpinner.classList.remove('hidden');
          distText.textContent = 'Calculating driving distance...';
        }

        try {
          const url = `/api/distance/?origin_lat=${encodeURIComponent(oLat)}&origin_lng=${encodeURIComponent(oLng)}&dest_lat=${encodeURIComponent(dLat)}&dest_lng=${encodeURIComponent(dLng)}`;
          const resp = await fetch(url);
          const data = await resp.json();
          if (distSpinner) distSpinner.classList.add('hidden');

          if (data.available) {
            lastDistance = data;
            refreshDistanceDisplay();
            if (typeof onDistanceUpdate === 'function') onDistanceUpdate(data);
          } else {
            lastDistance = null;
            distText.textContent = 'Fare discussed on call';
          }
        } catch (_) {
          lastDistance = null;
          if (distSpinner) distSpinner.classList.add('hidden');
          if (distText) distText.textContent = 'Fare discussed on call';
        }
      }

      function renderSuggestions(side, listEl, items, queryText) {
        listEl.innerHTML = '';
        if (!items || items.length === 0) {
          const emptyRow = document.createElement('div');
          emptyRow.className = 'px-4 py-3 text-xs text-slate-500 flex items-center justify-between gap-2';
          emptyRow.innerHTML = '<span>No match found. Tap <strong>Pick on map</strong> below.</span>';
          listEl.appendChild(emptyRow);
          listEl.classList.remove('hidden');
          return;
        }

        items.forEach((item) => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'w-full text-left px-3.5 py-2.5 hover:bg-brand-light border-b border-slate-100 last:border-b-0 transition-colors flex items-center gap-3';

          const pinCircle = document.createElement('span');
          pinCircle.className = 'w-8 h-8 rounded-full bg-slate-100 text-slate-600 flex items-center justify-center shrink-0';
          pinCircle.innerHTML = '<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/></svg>';

          const textWrap = document.createElement('div');
          textWrap.className = 'min-w-0 flex-1';

          const title = buildHighlightedTitle(item.name, queryText);

          const sub = document.createElement('span');
          sub.className = 'block text-[11px] text-slate-500 truncate mt-0.5';
          sub.textContent = item.address;

          textWrap.appendChild(title);
          textWrap.appendChild(sub);
          btn.appendChild(pinCircle);
          btn.appendChild(textWrap);

          btn.addEventListener('click', async () => {
            if (item.lat != null && item.lng != null) {
              clearSessionToken(side);
              setPoint(side, item);
              listEl.classList.add('hidden');
              return;
            }
            if (!item.place_id) return;

            btn.disabled = true;
            btn.classList.add('opacity-60');
            try {
              const token = getSessionToken(side);
              const url = `/api/places/details/?place_id=${encodeURIComponent(item.place_id)}&sessiontoken=${encodeURIComponent(token)}`;
              const resp = await fetch(url);
              const data = await resp.json();
              clearSessionToken(side);
              if (resp.ok && data.result && data.result.lat != null) {
                setPoint(side, {
                  ...item,
                  address: data.result.address || item.address,
                  lat: data.result.lat,
                  lng: data.result.lng,
                });
              } else {
                const err = document.getElementById(side === 'pickup' ? 'pickup-error' : 'drop-error');
                if (err) {
                  err.textContent = 'Could not load map coordinates. Please try again or Pick on map.';
                  err.classList.remove('hidden');
                }
              }
            } catch (_) {
              clearSessionToken(side);
            } finally {
              btn.disabled = false;
              btn.classList.remove('opacity-60');
              listEl.classList.add('hidden');
            }
          });
          listEl.appendChild(btn);
        });

        // Subtle attribution bar at bottom of dropdown
        const footer = document.createElement('div');
        footer.className = 'px-3.5 py-1.5 bg-slate-50 border-t border-slate-100 text-[10px] text-slate-400 flex items-center justify-end gap-1';
        footer.textContent =
          window.GHARTAK_MAPS_PROVIDER === 'google'
            ? 'Powered by Google Maps'
            : 'Samastipur & India Places · OpenStreetMap';
        listEl.appendChild(footer);

        listEl.classList.remove('hidden');
      }

      function showDefaultSuggestions(side, listEl) {
        const defaults =
          side === 'drop'
            ? (window.GHARTAK_POPULAR_DROPS || [])
            : (window.GHARTAK_POPULAR_PICKUPS || []);
        if (defaults.length > 0) {
          renderSuggestions(side, listEl, defaults, '');
        }
      }

      function attachAutocomplete(side, inputEl, listEl, clearBtn) {
        const fetchResults = createDebounced(async (q) => {
          if (q.length < 2) {
            showDefaultSuggestions(side, listEl);
            return;
          }
          try {
            const token = getSessionToken(side);
            const resp = await fetch(
              `/api/places/autocomplete/?q=${encodeURIComponent(q)}&side=${side}&sessiontoken=${encodeURIComponent(token)}`
            );
            const data = await resp.json();
            renderSuggestions(side, listEl, data.results || [], q);
          } catch (_) {
            showDefaultSuggestions(side, listEl);
          }
        }, 250);

        inputEl.addEventListener('focus', () => {
          const val = inputEl.value.trim();
          const latEl = side === 'pickup' ? pickupLat : dropLat;
          if (!val || val.length < 2) {
            showDefaultSuggestions(side, listEl);
          } else if (!latEl.value) {
            fetchResults(val);
          }
        });

        inputEl.addEventListener('input', () => {
          clearPointCoords(side);
          fetchResults(inputEl.value.trim());
        });

        if (clearBtn) {
          clearBtn.addEventListener('click', () => {
            inputEl.value = '';
            clearPointCoords(side);
            showDefaultSuggestions(side, listEl);
            inputEl.focus();
          });
        }

        document.addEventListener('click', (e) => {
          const wrap = inputEl.closest('#pickup-search-wrap, #drop-search-wrap');
          if (wrap && !wrap.contains(e.target)) {
            listEl.classList.add('hidden');
          }
        });
      }

      attachAutocomplete('pickup', pickupInput, pickupList, pickupClearBtn);
      attachAutocomplete('drop', dropInput, dropList, dropClearBtn);

      // GPS "Use my current location"
      if (gpsBtn) {
        gpsBtn.addEventListener('click', () => {
          const errEl = document.getElementById('pickup-error');
          if (!navigator.geolocation) {
            if (errEl) {
              errEl.textContent = 'Browser location not supported — select from list below or tap "Pick on map".';
              errEl.classList.remove('hidden');
            }
            showDefaultSuggestions('pickup', pickupList);
            return;
          }
          const origHtml = gpsBtn.innerHTML;
          gpsBtn.disabled = true;
          gpsBtn.textContent = 'Locating...';

          navigator.geolocation.getCurrentPosition(
            async (pos) => {
              const { latitude, longitude } = pos.coords;
              try {
                const resp = await fetch(`/api/places/reverse/?lat=${latitude}&lng=${longitude}`);
                const data = await resp.json();
                if (resp.ok && data.result) {
                  setPoint('pickup', data.result);
                } else {
                  setPoint('pickup', {
                    name: `GPS Pin (${latitude.toFixed(4)}, ${longitude.toFixed(4)})`,
                    address: 'Current Location',
                    lat: latitude,
                    lng: longitude,
                  });
                }
              } catch (_) {
                setPoint('pickup', {
                  name: `GPS Pin (${latitude.toFixed(4)}, ${longitude.toFixed(4)})`,
                  address: 'Current Location',
                  lat: latitude,
                  lng: longitude,
                });
              } finally {
                gpsBtn.disabled = false;
                gpsBtn.innerHTML = origHtml;
              }
            },
            () => {
              gpsBtn.disabled = false;
              gpsBtn.innerHTML = origHtml;
              if (errEl) {
                errEl.textContent = 'Location permission denied/unavailable — choose from the list or tap "Pick on map".';
                errEl.classList.remove('hidden');
              }
              showDefaultSuggestions('pickup', pickupList);
            },
            { enableHighAccuracy: true, timeout: 8000 }
          );
        });
      }

      // Leaflet Map Modal Picker
      const mapModal = document.getElementById('map-picker-modal');
      const mapClose = document.getElementById('map-picker-close');
      const mapConfirm = document.getElementById('map-picker-confirm');
      const mapPickedLabel = document.getElementById('map-picked-address');
      let activeMapSide = 'pickup';
      let leafletMap = null;
      let leafletMarker = null;
      let pendingPin = null;
      let lastDistance = null;
      const sessionTokens = { pickup: '', drop: '' };

      function generateSessionToken() {
        if (window.crypto && typeof window.crypto.randomUUID === 'function') {
          return window.crypto.randomUUID();
        }
        return 'gt-' + Math.random().toString(36).slice(2) + Date.now().toString(36);
      }

      function getSessionToken(side) {
        if (!sessionTokens[side]) {
          sessionTokens[side] = generateSessionToken();
        }
        return sessionTokens[side];
      }

      function clearSessionToken(side) {
        sessionTokens[side] = '';
      }

      function getSelectedTripMode() {
        const checked = document.querySelector('input[name="trip_mode"]:checked');
        return checked ? checked.value : 'one_way';
      }

      function refreshDistanceDisplay() {
        if (!lastDistance || !lastDistance.available || !distStrip || !distText) return;
        const serviceType = document.getElementById('booking-service-type');
        if (serviceType && serviceType.value === 'local') {
          hideDistanceStrip();
          return;
        }
        const oneWayKm = Number(lastDistance.distance_km);
        if (!Number.isFinite(oneWayKm)) return;
        distStrip.classList.remove('hidden');
        if (getSelectedTripMode() === 'round_trip') {
          const totalKm = Math.round(oneWayKm * 2 * 10) / 10;
          distText.textContent = `🛣️ Total: ${totalKm} km (Round Trip · ${oneWayKm} km × 2) · approx ${lastDistance.duration_text} each way · Fare discussed on call`;
        } else {
          distText.textContent = `🛣️ Total: ${oneWayKm} km · approx ${lastDistance.duration_text} · Fare discussed on call`;
        }
      }

      async function reversePin(lat, lng) {
        if (mapPickedLabel) mapPickedLabel.textContent = 'Finding address...';
        pendingPin = {
          name: `Pinned (${lat.toFixed(4)}, ${lng.toFixed(4)})`,
          address: 'Samastipur Region, Bihar',
          lat: Number(lat.toFixed(6)),
          lng: Number(lng.toFixed(6)),
        };
        try {
          const resp = await fetch(`/api/places/reverse/?lat=${lat}&lng=${lng}`);
          const data = await resp.json();
          if (resp.ok && data.result) {
            pendingPin = data.result;
          }
        } catch (_) { }
        if (mapPickedLabel) {
          mapPickedLabel.textContent = pendingPin.display_name || pendingPin.name;
        }
      }

      function openMapPicker(side) {
        if (!mapModal || typeof L === 'undefined') return;
        activeMapSide = side;
        mapModal.classList.remove('hidden');

        const existingLat = parseFloat((side === 'pickup' ? pickupLat.value : dropLat.value) || SAMASTIPUR_COORDS[0]);
        const existingLng = parseFloat((side === 'pickup' ? pickupLng.value : dropLng.value) || SAMASTIPUR_COORDS[1]);
        const startCoords = [
          Number.isFinite(existingLat) ? existingLat : SAMASTIPUR_COORDS[0],
          Number.isFinite(existingLng) ? existingLng : SAMASTIPUR_COORDS[1],
        ];

        setTimeout(() => {
          if (!leafletMap) {
            leafletMap = L.map('leaflet-map-canvas').setView(startCoords, 13);
            L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
              maxZoom: 19,
              attribution: '&copy; OpenStreetMap contributors',
            }).addTo(leafletMap);

            leafletMarker = L.marker(startCoords, { draggable: true }).addTo(leafletMap);
            leafletMarker.on('dragend', (ev) => {
              const pos = ev.target.getLatLng();
              reversePin(pos.lat, pos.lng);
            });
            leafletMap.on('click', (ev) => {
              leafletMarker.setLatLng(ev.latlng);
              reversePin(ev.latlng.lat, ev.latlng.lng);
            });
          } else {
            leafletMap.invalidateSize();
            leafletMap.setView(startCoords, 13);
            leafletMarker.setLatLng(startCoords);
          }
          reversePin(startCoords[0], startCoords[1]);
        }, 100);
      }

      document.querySelectorAll('[data-pick-map]').forEach((btn) => {
        btn.addEventListener('click', () => {
          openMapPicker(btn.getAttribute('data-pick-map'));
        });
      });

      if (mapClose) {
        mapClose.addEventListener('click', () => mapModal.classList.add('hidden'));
      }
      if (mapModal) {
        mapModal.addEventListener('click', (e) => {
          if (e.target === mapModal) mapModal.classList.add('hidden');
        });
      }
      if (mapConfirm) {
        mapConfirm.addEventListener('click', () => {
          if (pendingPin) setPoint(activeMapSide, pendingPin);
          mapModal.classList.add('hidden');
        });
      }

      syncClearBtn('pickup');
      syncClearBtn('drop');

      return { setPoint, triggerDistanceCheck, hideDistanceStrip, refreshDistanceDisplay };
    },
  };
})();
