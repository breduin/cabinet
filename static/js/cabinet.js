(function () {
  "use strict";

  function setMessage(text, isError) {
    var box = document.querySelector('[data-testid="messages"]');
    if (!box) return;
    box.innerHTML = "";
    if (!text) {
      box.hidden = true;
      return;
    }
    var alert = document.createElement("div");
    alert.className = "alert py-2 px-3 mb-2 " + (isError ? "alert-danger" : "alert-success");
    alert.setAttribute("role", "alert");
    alert.textContent = text;
    box.appendChild(alert);
    box.hidden = false;
  }

  function updateItem(itemId, data) {
    if (!itemId) return;
    document.querySelectorAll('[data-item-id="' + itemId + '"]').forEach(function (node) {
      var subtotal = node.querySelector("[data-item-subtotal]");
      if (subtotal && data.subtotal !== undefined) subtotal.textContent = data.subtotal;
      var input = node.querySelector(".qty-input");
      if (input && data.quantity !== undefined) {
        input.value = data.quantity;
        input.dataset.saved = String(data.quantity);
      }
    });
  }

  function saveQuantity(input) {
    var form = input.form;
    if (!form) return;

    var itemNode = input.closest("[data-item-id]");
    var itemId = itemNode ? itemNode.getAttribute("data-item-id") : "";
    var previous = input.dataset.saved || "";
    var value = input.value.trim();

    if (value === previous) return;
    if (!/^\d+$/.test(value) || Number(value) <= 0) {
      input.value = previous;
      setMessage("Количество должно быть целым числом больше нуля", true);
      return;
    }

    var body = new FormData(form);
    body.set("quantity", value);
    fetch(form.action, {
      method: "POST",
      body: body,
      headers: { "X-Requested-With": "XMLHttpRequest" },
      credentials: "same-origin",
    })
      .then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok || !data.ok) {
            throw new Error((data && data.error) || "Не удалось сохранить количество");
          }
          return data;
        });
      })
      .then(function (data) {
        updateItem(itemId, data);
        var total = document.querySelector('[data-testid="total"]');
        if (total && data.total !== undefined) total.textContent = data.total;
        setMessage(data.message || "Количество обновлено", false);
      })
      .catch(function (error) {
        input.value = previous;
        setMessage(error.message || "Не удалось сохранить количество", true);
      });
  }

  document.addEventListener("change", function (event) {
    var input = event.target && event.target.closest ? event.target.closest(".qty-input") : null;
    if (input) saveQuantity(input);
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Enter") return;
    var input = event.target && event.target.closest ? event.target.closest(".qty-input") : null;
    if (!input) return;
    event.preventDefault();
    input.blur();
  });

  document.addEventListener("submit", function (event) {
    if (event.target && event.target.matches && event.target.matches(".qty-form")) {
      event.preventDefault();
    }
  });

  document.querySelectorAll(".qty-input").forEach(function (input) {
    input.dataset.saved = input.value;
  });
})();
