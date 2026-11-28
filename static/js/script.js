document.addEventListener("DOMContentLoaded", function () {
    // 1. Prevent patients from selecting past dates in the booking calendar
    const today = new Date().toISOString().split("T")[0];
    const dateInputs = document.querySelectorAll('input[type="date"]');
    dateInputs.forEach(function (input) {
        input.setAttribute("min", today);
    });

    // 2. Ask for confirmation before cancelling a scheduled appointment
    const cancelForms = document.querySelectorAll('form[action*="/cancel/"]');
    cancelForms.forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const confirmed = confirm("Are you sure you want to cancel this appointment?");
            if (!confirmed) {
                event.preventDefault();
            }
        });
    });

    // 3. Automatically fade out alert banners after 4 seconds
    const alerts = document.querySelectorAll(".alert");
    alerts.forEach(function (alertBox) {
        setTimeout(function () {
            alertBox.style.transition = "opacity 0.5s ease";
            alertBox.style.opacity = "0";
            setTimeout(function () {
                alertBox.remove();
            }, 500);
        }, 4000);
    });
});
