(function () {
    var form = document.querySelector(".month-picker");
    if (!form) {
        return;
    }
    var input = form.querySelector(".month-input");
    var button = form.querySelector(".month-title-button");

    // Browsers without a native month picker keep the plain field
    if (input.type !== "month") {
        return;
    }

    var initialValue = input.value;
    form.classList.add("is-enhanced");
    input.tabIndex = -1;
    button.hidden = false;

    button.addEventListener("click", function () {
        if (typeof input.showPicker === "function") {
            input.showPicker();
        } else {
            input.focus();
            input.click();
        }
    });

    var touch = window.matchMedia("(pointer: coarse)");
    var pending = false;

    // Reload only when a different month is chosen. On touch screens the wheel fires
    // "change" while it spins, so wait until the picker closes (the field loses focus)
    input.addEventListener("change", function () {
        if (!input.value || input.value === initialValue) {
            return;
        }
        if (touch.matches) {
            pending = true;
        } else {
            form.submit();
        }
    });

    input.addEventListener("blur", function () {
        if (pending && input.value && input.value !== initialValue) {
            form.submit();
        }
    });
})();