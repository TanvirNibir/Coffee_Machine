/** The barista screen and the customer order screen. Both follow the same queue. */
(() => {
    const onBoard = document.body.classList.contains('board-page');
    let queue = { making: [], ready: [] };
    let known = null; // ids already seen, to notice what is new
    let sound = null;

    async function refresh() {
        queue = await Api.get('/queue');
        const ids = new Set((onBoard ? queue.ready : queue.making).map((o) => o.id));
        const fresh = known ? [...ids].filter((id) => !known.has(id)) : [];
        known = ids;
        (onBoard ? drawBoard : drawPass)();
        if (fresh.length && sound) chime();
    }

    function drawBoard() {
        const number = (o) => `<div class="number"><b>${o.call}</b>${o.customer_name ? `<span>${esc(o.customer_name)}</span>` : ''}</div>`;
        $('#board-making').innerHTML = queue.making.map(number).join('');
        $('#board-ready').innerHTML = [...queue.ready].reverse().map(number).join('');
    }

    function drawPass() {
        const where = (o) => [o.customer_name, o.table_number && `Table ${o.table_number}`, o.order_type === 'take-away' ? 'Take away' : !o.table_number && 'Dine in'].filter(Boolean).join(', ');
        $('#making').innerHTML = queue.making.map((o) => `
            <article class="job" data-since="${o.created_at}">
                <header><b>${o.call}</b><span>${esc(where(o))}</span><time></time></header>
                <ul>${o.items.map((i) => `<li><strong>${i.quantity} ${esc(title(i.name))}</strong>${[...i.options.map((x) => x.name), i.note].filter(Boolean).map((x) => `<p>${esc(x)}</p>`).join('')}</li>`).join('')}</ul>
                <button type="button" class="btn primary" data-id="${o.id}" data-step="ready">Ready</button>
            </article>`).join('') || '<p class="empty">No orders waiting.</p>';
        $('#ready').innerHTML = queue.ready.map((o) => `
            <div class="pick"><b>${o.call}</b><span>${esc(o.customer_name || o.items.map((i) => title(i.name)).join(', '))}</span>
                <button type="button" class="btn" data-id="${o.id}" data-step="making">Undo</button>
                <button type="button" class="btn" data-id="${o.id}" data-step="collected">Collected</button></div>`).join('') || '<p class="empty">None.</p>';
        tick();
    }

    /** Minutes since the order; the ticket header changes colour after 4 and 8. */
    function tick() {
        $$('.job').forEach((job) => {
            const seconds = Math.max(0, (Date.now() - new Date(job.dataset.since)) / 1000);
            $('time', job).textContent = `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;
            job.dataset.late = seconds > 480 ? 'very' : seconds > 240 ? 'some' : 'no';
        });
    }

    function chime() {
        [660, 880].forEach((pitch, i) => {
            const tone = sound.createOscillator();
            const volume = sound.createGain();
            const at = sound.currentTime + i * 0.16;
            tone.frequency.value = pitch;
            volume.gain.setValueAtTime(0.25, at);
            volume.gain.exponentialRampToValueAtTime(0.001, at + 0.5);
            tone.connect(volume).connect(sound.destination);
            tone.start(at);
            tone.stop(at + 0.5);
        });
    }

    document.addEventListener('click', (event) => {
        const button = event.target.closest('[data-step]');
        if (button) {
            withButton(button, async () => {
                await Api.post(`/orders/${button.dataset.id}/progress`, { step: button.dataset.step });
                await refresh();
            });
        }
    });
    $('#sound-btn')?.addEventListener('click', (event) => {
        // Browsers only allow sound after a tap, so it starts off
        if (sound) { sound.close(); sound = null; } else { sound = new AudioContext(); chime(); }
        event.currentTarget.setAttribute('aria-pressed', Boolean(sound));
        event.currentTarget.textContent = sound ? 'Sound on' : 'Sound off';
    });

    const loop = () => refresh().catch(() => {}).finally(() => setTimeout(loop, 4000));
    loop();
    setInterval(tick, 1000);
})();
