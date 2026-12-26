// ShopCore frontend entry script (ES6+)
document.addEventListener("DOMContentLoaded", () => {
  // Auto-dismiss non-critical flash messages after 5 seconds.
  const alerts = document.querySelectorAll(".alert.alert-dismissible");
  alerts.forEach((alertEl) => {
    window.setTimeout(() => {
      if (window.bootstrap && alertEl.classList.contains("show")) {
        const instance = window.bootstrap.Alert.getOrCreateInstance(alertEl);
        instance.close();
      }
    }, 5000);
  });
});
