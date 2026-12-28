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
        (onBoard ? drawBoard : drawPass)(fresh);
        if (fresh.length && sound) chime();
    }

    function drawBoard(fresh) {
        const number = (o) => `<div class="number ${fresh.includes(o.id) ? 'fresh' : ''}"><b>${o.call}</b>${o.customer_name ? `<span>${esc(o.customer_name)}</span>` : ''}</div>`;
        $('#board-making').innerHTML = queue.making.map(number).join('') || '<p>No orders waiting</p>';
        $('#board-ready').innerHTML = [...queue.ready].reverse().map(number).join('') || '<p>Your number shows here when it is ready</p>';
    }

    function drawPass(fresh) {
        $('#making').innerHTML = queue.making.map((o) => `
            <article class="job ${fresh.includes(o.id) ? 'fresh' : ''}" data-since="${o.created_at}">
                <header><b>${o.call}</b><span>${esc(o.customer_name || (o.order_type === 'take-away' ? 'Take away' : 'Dine in'))}
                    <small>${o.customer_name ? (o.order_type === 'take-away' ? 'Take away' : 'Dine in') : ''}${o.table_number ? ` Table ${esc(o.table_number)}` : ''}</small></span>
                    <time></time></header>
                <ul>${o.items.map((i) => `<li>${Art.img(i)}<div><strong>${i.quantity > 1 ? `<em>${i.quantity} ×</em> ` : ''}${esc(title(i.name))}</strong>
                    ${i.options.map((x) => `<span class="mod">${esc(x.name)}</span>`).join('')}${i.note ? `<span class="mod note">${esc(i.note)}</span>` : ''}</div></li>`).join('')}</ul>
                <button type="button" class="charge" data-id="${o.id}" data-step="ready">Ready</button>
            </article>`).join('') || `<div class="calm">${Art.img({ image: 'flatwhite' })}<p>Nothing to make. New orders show up here by themselves.</p></div>`;
        $('#ready').innerHTML = queue.ready.map((o) => `
            <div class="pick"><b>${o.call}</b><span>${esc(o.customer_name || o.items.map((i) => title(i.name)).join(', '))}</span>
                <button type="button" class="btn" data-id="${o.id}" data-step="making">Undo</button>
                <button type="button" class="btn primary" data-id="${o.id}" data-step="collected">Collected</button></div>`).join('') || '<p class="empty">Nothing waiting.</p>';
        tick();
    }

    /** Minutes since the order, warmer as it gets late. */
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
