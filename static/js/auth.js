/** Sign in, first-run setup and forced password change share one form. */
(() => {
    const form = $('#auth-form');
    const mode = form.dataset.mode;
    const error = $('#auth-error');

    $('#wall').innerHTML = ['flatwhite', 'croissant', 'icedtea', 'matcha', 'doughnut', 'cappuccino', 'cake', 'latte', 'cookie']
        .map((image) => `<div style="--ground:${Art.ground({ image })}">${Art.img({ image })}</div>`).join('');

    if (mode === 'setup') {
        const zones = Intl.supportedValuesOf?.('timeZone') || [];
        const here = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
        $('#timezones').innerHTML = zones.map((zone) => `<option value="${esc(zone)}">`).join('');
        form.timezone.value = here;
    }

    const send = {
        login: () => Api.post('/auth/login', { username: form.username.value, password: form.password.value }),
        password: () => Api.post('/auth/password', { current_password: form.current_password.value, new_password: form.password.value }),
        setup: () => Api.post('/setup', {
            setup_code: form.setup_code?.value,
            username: form.username.value,
            password: form.password.value,
            shop_name: form.shop_name.value,
            currency_symbol: form.currency_symbol.value,
            tax_rate: Number(form.tax_rate.value) / 100,
            prices_include_tax: form.prices_include_tax.value === 'yes',
            timezone: form.timezone.value,
        }),
    };

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const button = $('[type=submit]', form);
        error.hidden = true;
        if (form.repeat && form.repeat.value !== form.password.value) {
            error.textContent = 'The two passwords are not the same.';
            error.hidden = false;
            return;
        }
        button.disabled = true;
        try {
            await send[mode]();
            location.href = '/';
        } catch (problem) {
            error.textContent = problem.message;
            error.hidden = false;
            button.disabled = false;
        }
    });
})();
