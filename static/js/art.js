/** Picks the picture and background colour for a menu item. */
const Art = (() => {
    const FOLDER = `${document.documentElement.dataset.static}img/items/`;
    // picture: [label, background, words that select it by name]
    const PICTURES = {
        espresso: ['Espresso', '#F6C79C', /espresso|ristretto|lungo/],
        macchiato: ['Macchiato', '#FBD774', /macchiato|cortado|piccolo/],
        americano: ['Mug of coffee', '#F9C9B6', /americano|filter|black coffee|batch|drip|long black/],
        cappuccino: ['Cappuccino', '#BFE3D0', /cappuccino/],
        flatwhite: ['Flat white', '#FFD45E', /flat white/],
        matcha: ['Matcha', '#FBC4D4', /matcha/],
        chai: ['Chai', '#FFC37D', /chai|turmeric/],
        latte: ['Latte', '#CDBBF3', /latte|café au lait|cafe au lait/],
        mocha: ['Mocha', '#F9B4A2', /moc(ha|ca)/],
        hotchoc: ['Hot chocolate', '#B5D6F8', /chocolate|cocoa/],
        icedtea: ['Iced tea', '#9FE0D4', /iced tea|ice tea|lemonade/],
        icedcoffee: ['Iced coffee', '#A8DCF4', /iced|cold brew|frapp|freddo/],
        juice: ['Juice', '#FFB9C9', /juice|smoothie|soda|cola|squash/],
        greentea: ['Green tea', '#E3EE9F', /green|mint|jasmine|sencha/],
        earlgrey: ['Earl Grey', '#BACBF9', /earl|oolong|white tea/],
        herbaltea: ['Herbal tea', '#FCC7DC', /herb|berry|rooibos|camomile|chamomile|fruit|hibiscus/],
        blacktea: ['Black tea', '#FFCB8A', /tea/],
        croissant: ['Croissant', '#AFC8F8', /croissant|danish|pastry/],
        muffin: ['Muffin', '#FFCBDA', /muffin|cupcake/],
        doughnut: ['Doughnut', '#FFE16E', /do(ugh)?nut/],
        bagel: ['Bagel', '#B4E2C6', /bagel|pretzel|roll/],
        cookie: ['Cookie', '#BDE3F5', /cookie|biscuit/],
        sandwich: ['Sandwich', '#FFC58C', /sandwich|toast|panini|wrap|burger|focaccia|salad|soup/],
        brownie: ['Brownie', '#F7B5CC', /brownie|bar\b/],
        cinnamon: ['Cinnamon bun', '#D3E4A4', /cinnamon|bun|pulla|korvapuusti/],
        cake: ['Cake', '#D2C4F8', /cake|tart|pie|slice/],
    };

    function key(item) {
        if (PICTURES[item.image]) return item.image;
        const name = (item.name || '').toLowerCase();
        const named = Object.keys(PICTURES).find((k) => PICTURES[k][2].test(name));
        if (named) return named;
        if (item.category === 'tea') return 'blacktea';
        if (item.milk) return 'latte';
        return item.coffee || item.category === 'coffee' ? 'americano' : item.water ? 'juice' : 'cake';
    }

    return {
        key,
        library: Object.entries(PICTURES).map(([id, [label, ground]]) => ({ id, label, ground })),
        ground: (item) => PICTURES[key(item)][1],
        file: (id) => `${FOLDER}${id}.webp`,
        /** An <img> for the item: the shop's own photo if there is one. */
        img(item) {
            const photo = item.photo || (item.has_photo ? `/api/menu/${item.id}/photo` : null);
            return photo
                ? `<img class="art photo" src="${esc(photo)}" alt="" draggable="false">`
                : `<img class="art" src="${this.file(key(item))}" alt="" draggable="false" style="--ground:${this.ground(item)}">`;
        },
    };
})();
