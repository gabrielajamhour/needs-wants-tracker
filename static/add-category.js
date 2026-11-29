// Small screens: the "Add a category" form hides behind an "+ Add" button.
// Without JavaScript (or on wide screens) the form is always visible.
(function () {
    const form = document.getElementById("add-category");
    const toggle = document.getElementById("add-toggle");
    const cancel = form && form.querySelector("[data-add-cancel]");
    if (!form || !toggle || !cancel) return;

    const phone = window.matchMedia("(max-width: 800px)");
    let open = form.hasAttribute("data-open");

    function render() {
        const isPhone = phone.matches;
        form.hidden = isPhone && !open;
        toggle.hidden = !isPhone || open;
        cancel.hidden = !isPhone;
        toggle.setAttribute("aria-expanded", String(isPhone && open));
    }

    toggle.addEventListener("click", function () {
        open = true;
        render();
        form.querySelector("#name").focus();
    });

    cancel.addEventListener("click", function () {
        open = false;
        render();
        toggle.focus();
    });

    phone.addEventListener("change", render);
    render();
})();