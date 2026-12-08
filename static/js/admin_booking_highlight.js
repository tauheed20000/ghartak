document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-booking-overdue="1"]').forEach((marker) => {
    const row = marker.closest('tr');
    if (row) {
      row.style.backgroundColor = '#FEE2E2';
      row.style.color = '#7F1D1D';
    }
  });
});
