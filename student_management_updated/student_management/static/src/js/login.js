/* ANSR login: adds a Show / Hide button to the password field.
   The field stays inside Odoo's own login form, so submitting works as usual. */
(function () {
    "use strict";

    function init() {
        var input = document.querySelector('.oe_login_form input[name="password"]');
        if (!input || input.dataset.ansrToggle) {
            return;
        }
        input.dataset.ansrToggle = "1";

        var wrap = document.createElement("div");
        wrap.className = "o_ansr_pw";
        input.parentNode.insertBefore(wrap, input);
        wrap.appendChild(input);

        var button = document.createElement("button");
        button.type = "button";
        button.className = "o_ansr_pw_toggle";
        button.textContent = "Show";
        button.setAttribute("aria-label", "Show password");
        button.addEventListener("click", function () {
            var reveal = input.type === "password";
            input.type = reveal ? "text" : "password";
            button.textContent = reveal ? "Hide" : "Show";
            button.setAttribute("aria-label", reveal ? "Hide password" : "Show password");
        });
        wrap.appendChild(button);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
