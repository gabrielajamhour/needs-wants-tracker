// Category suggestion on the expense form: after a pause in typing the name, ask the
// server which category was used most for it and offer a "Use" button. Nothing is
// chosen without a click. The address to ask comes from the box's data-suggest-url.
(function () {
    const nameInput = document.getElementById("name");
    const select = document.getElementById("category_id");
    const box = document.getElementById("suggestion");
    const label = document.getElementById("suggestion-label");
    const useButton = document.getElementById("suggestion-use");

    // Only the expense form has all of these; anywhere else the script does nothing
    if (!nameInput || !select || !box || !label || !useButton || !box.dataset.suggestUrl) {
        return;
    }

    const suggestUrl = box.dataset.suggestUrl;
    const DELAY = 300; // wait for a pause in typing before asking

    let timer = null;
    let current = null; // The suggestion currently shown

    function capitalize(text) {
        return text.charAt(0).toUpperCase() + text.slice(1);
    }

    // Hide the suggestion and forget it
    function hide() {
        box.hidden = true;
        current = null;
    }

    async function fetchSuggestion() {
        const name = nameInput.value.trim();

        if (!name) {
            hide();
            return;
        }

        try {
            const url = new URL(suggestUrl, window.location.href);
            url.searchParams.set("name", name);

            const response = await fetch(url);

            if (!response.ok) {
                hide();
                return;
            }

            const data = await response.json();

            // Ignore the answer if the user kept typing in the meantime
            if (nameInput.value.trim() !== name) {
                return;
            }

            // No button for a category that is already selected
            if (!data.suggestion || String(data.suggestion.id) === select.value) {
                hide();
                return;
            }

            current = data.suggestion;
            label.textContent =
                current.emoji + " " + capitalize(current.name) + " · " + capitalize(current.type);
            useButton.textContent = "Use";
            box.hidden = false;
        } catch (error) {
            hide();
        }
    }

    nameInput.addEventListener("input", function () {
        clearTimeout(timer);
        timer = setTimeout(fetchSuggestion, DELAY);
    });

    useButton.addEventListener("click", function () {
        if (current) {
            select.value = String(current.id);
            // Changing the value by code fires no event, so tell the form (the draft listens to it)
            select.dispatchEvent(new Event("change", { bubbles: true }));
            hide();
        }
    });

    // A category chosen by hand makes the suggestion pointless
    select.addEventListener("change", hide);
})();
