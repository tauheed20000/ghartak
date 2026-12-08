(function () {
  const SAMASTIPUR_COORDS = [25.86, 85.78];

  function createDebounced(fn, delayMs) {
    let timer = null;
    return function (...args) {
      clearTimeout(timer);
      timer = setTimeout(() => fn.apply(this, args), delayMs);
    };
  }

  window.GharTakMaps = {
    init(onDistanceUpdate) {
      const pickupInput = document.getElementById('pickup-from');
      const pickupAddr = document.getElementById('pickup-address');
      const pickupLat = document.getElementById('pickup-lat');
      const pickupLng = document.getElementById('pickup-lng');
      const pickupList = document.getElementById('pickup-suggestions');
      const pickupBadge = document.getElementById('pickup-status-badge');

      const dropInput = document.getElementById('drop-to');
      const dropAddr = document.getElementById('drop-address');
      const dropLat = document.getElementById('drop-lat');
      const dropLng = document.getElementById('drop-lng');
      const dropList = document.getElementById('drop-suggestions');
      const dropBadge = document.getElementById('drop-status-badge');

      const gpsBtn = document.getElementById('use-current-location');
      const distStrip = document.getElementById('distance-strip');
      const distSpinner = document.getElementById('distance-spinner');
      const distText = document.getElementById('distance-text');

      if (!pickupInput || !dropInput) return;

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
        hideDistanceStrip();
      }

      function hideDistanceStrip() {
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
            distText.textContent = `🛣️ ${data.distance_km} km · approx ${data.duration_text} · Fare discussed on call`;
            if (typeof onDistanceUpdate === 'function') onDistanceUpdate(data);
          } else {
            distText.textContent = 'Fare discussed on call';
          }
        } catch (_) {
          if (distSpinner) distSpinner.classList.add('hidden');
          if (distText) distText.textContent = 'Fare discussed on call';
        }
      }

      function renderSuggestions(side, listEl, items) {
        listEl.innerHTML = '';
        if (!items || items.length === 0) {
          listEl.classList.add('hidden');
          return;
        }
        items.forEach((item) => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'w-full text-left px-3.5 py-2.5 hover:bg-brand-light border-b border-slate-100 last:border-b-0 transition-colors flex items-start gap-2.5';

          const pin = document.createElement('span');
          pin.className = 'text-brand-green mt-0.5 text-xs shrink-0';
          pin.textContent = '📍';

          const textWrap = document.createElement('div');
          textWrap.className = 'min-w-0';

          const title = document.createElement('span');
          title.className = 'block text-xs sm:text-sm font-bold text-brand-navy truncate';
          title.textContent = item.name;

          const sub = document.createElement('span');
          sub.className = 'block text-[11px] text-slate-500 truncate';
          sub.textContent = item.address;

          textWrap.appendChild(title);
          textWrap.appendChild(sub);
          btn.appendChild(pin);
          btn.appendChild(textWrap);

          btn.addEventListener('click', () => {
            setPoint(side, item);
            listEl.classList.add('hidden');
          });
          listEl.appendChild(btn);
        });
        listEl.classList.remove('hidden');
      }

      function attachAutocomplete(side, inputEl, listEl) {
        const fetchResults = createDebounced(async (q) => {
          if (q.length < 3) {
            listEl.classList.add('hidden');
            return;
          }
          try {
            const resp = await fetch(`/api/places/autocomplete/?q=${encodeURIComponent(q)}`);
            const data = await resp.json();
            renderSuggestions(side, listEl, data.results || []);
          } catch (_) {
            listEl.classList.add('hidden');
          }
        }, 400);

        inputEl.addEventListener('input', () => {
          clearPointCoords(side);
          fetchResults(inputEl.value.trim());
        });

        document.addEventListener('click', (e) => {
          if (!listEl.contains(e.target) && e.target !== inputEl) {
            listEl.classList.add('hidden');
          }
        });
      }

      attachAutocomplete('pickup', pickupInput, pickupList);
      attachAutocomplete('drop', dropInput, dropList);

      // GPS "Use my current location"
      if (gpsBtn) {
        gpsBtn.addEventListener('click', () => {
          if (!navigator.geolocation) {
            alert('Geolocation is not supported in your browser. Please search or pick on map.');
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
              alert('Could not access GPS location. Please allow location access or pick on map.');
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
        } catch (_) {}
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

      return { setPoint, triggerDistanceCheck, hideDistanceStrip };
    },
  };
})();
