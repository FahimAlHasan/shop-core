// Dynamic Fetch API updates for cart quantity changes and removals.
// Falls back cleanly to standard HTML POST forms if JavaScript is disabled.
document.addEventListener("DOMContentLoaded", () => {
  const feedbackEl = document.getElementById("cart-feedback");
  const badgeEl = document.getElementById("cart-badge");
  const summaryCountEl = document.getElementById("cart-summary-count");
  const subtotalEl = document.getElementById("cart-subtotal");

  function showFeedback(message, type = "success") {
    if (!feedbackEl) return;
    feedbackEl.innerHTML = "";
    const alert = document.createElement("div");
    alert.className = `alert alert-${type} alert-dismissible fade show`;
    alert.setAttribute("role", "alert");
    alert.textContent = message;
    feedbackEl.appendChild(alert);
  }

  function updateSummary(cart) {
    if (!cart) return;
    if (badgeEl) badgeEl.textContent = String(cart.item_count);
    if (summaryCountEl) summaryCountEl.textContent = String(cart.item_count);
    if (subtotalEl) subtotalEl.textContent = `$${cart.subtotal}`;

    const itemsById = new Map(
      cart.items.map((item) => [String(item.product_id), item]),
    );
    document.querySelectorAll("tr[data-product-id]").forEach((row) => {
      const id = row.getAttribute("data-product-id");
      const item = itemsById.get(id);
      if (!item) {
        row.remove();
        return;
      }
      const totalCell = row.querySelector(".js-line-total");
      if (totalCell) totalCell.textContent = `$${item.line_total}`;
    });

    if (cart.item_count === 0) {
      window.location.reload();
    }
  }

  async function submitCartForm(form) {
    const formData = new FormData(form);
    const csrfToken = formData.get("csrfmiddlewaretoken") || "";

    const response = await fetch(form.action, {
      method: "POST",
      headers: {
        "X-CSRFToken": csrfToken,
        "X-Requested-With": "XMLHttpRequest",
        Accept: "application/json",
      },
      body: formData,
    });

    const data = await response.json();
    if (!response.ok) {
      showFeedback(data.error || "Could not update cart.", "danger");
      updateSummary(data.cart);
      return;
    }
    showFeedback(data.message || "Cart updated.", "success");
    updateSummary(data.cart);
  }

  document.querySelectorAll(".js-cart-update-form, .js-cart-remove-form").forEach((form) => {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      submitCartForm(form).catch(() => {
        showFeedback("Network error while updating cart. Please try again.", "danger");
      });
    });
  });
});
