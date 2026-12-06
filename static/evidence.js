document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("link-builder");
    if (!form) return;

    const source = form.elements.source;
    const medium = form.elements.medium;
    const campaign = form.elements.campaign;
    const error = document.getElementById("link-error");
    const result = document.getElementById("link-result");
    const output = document.getElementById("link-output");
    const open = document.getElementById("link-open");
    const copy = document.getElementById("link-copy");

    const MEDIUMS = {
        instagram: [["paid_social", "Paid social"], ["influencer", "Influencer"]],
        facebook: [["paid_social", "Paid social"], ["influencer", "Influencer"]],
        tiktok: [["paid_social", "Paid social"], ["influencer", "Influencer"]],
        friend_referral: [["referral", "Referral"]]
    };

    function updateMediums() {
        medium.replaceChildren(...MEDIUMS[source.value].map(([value, label]) => {
            const option = document.createElement("option");
            option.value = value;
            option.textContent = label;
            return option;
        }));
        result.hidden = true;
    }

    source.addEventListener("change", updateMediums);
    form.addEventListener("input", () => { result.hidden = true; });

    form.addEventListener("submit", event => {
        event.preventDefault();
        error.textContent = "";

        const name = campaign.value.trim().toLowerCase();

        if (!/^[a-z0-9_-]{1,80}$/.test(name)) {
            error.textContent =
                "Campaign name: use letters, numbers, underscores or hyphens.";
            result.hidden = true;
            return;
        }

        const query = new URLSearchParams({
            utm_source: source.value,
            utm_medium: medium.value,
            utm_campaign: name
        });

        const url = `${window.location.origin}/?${query}`;
        output.value = url;
        open.href = url;
        result.hidden = false;
    });

    copy.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(output.value);
            copy.textContent = "Copied";
        } catch {
            output.select();
            copy.textContent = "Press Ctrl+C";
        }
        setTimeout(() => { copy.textContent = "Copy link"; }, 2000);
    });

    updateMediums();
});
