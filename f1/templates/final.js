// ===== PESTAÑA FINAL =====
// Lo mismo que la página de 2027, en cuatro partes:
//  - antes de la última carrera: la pelea por el título con cuenta regresiva;
//  - al terminar: la coronación (semáforo, campeón, podio, papel picado y
//    tabla final), los premios en cartas y "tu temporada" en historias.
// Se revela sola cuando termina la temporada (data-terminada="1"). Antes,
// con ?final=1 en la dirección se ve como demo con los puntos de hoy.
(function () {
    var panel = document.getElementById('panel-final');
    if (!panel) return;
    var terminada = panel.getAttribute('data-terminada') === '1';
    var previa = /[?&]final=1\b/.test(location.search);
    var revelado = panel.querySelector('.fin-revelado');
    var quieto = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // Fechas en el horario del que mira.
    panel.querySelectorAll('[data-fecha]').forEach(function (el) {
        var iso = el.getAttribute('data-fecha');
        if (!iso) return;
        var d = new Date(iso);
        el.textContent = d.toLocaleDateString('es-AR', { weekday: 'long', day: 'numeric', month: 'long' })
            + ', ' + d.toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    });

    // Cuenta regresiva a la última carrera.
    var cuenta = panel.querySelector('.fin-cuenta');
    if (cuenta && cuenta.getAttribute('data-hasta')) {
        var hasta = new Date(cuenta.getAttribute('data-hasta')).getTime();
        var numeros = cuenta.querySelectorAll('b');
        var pintar = function () {
            var ms = Math.max(0, hasta - Date.now());
            var partes = [Math.floor(ms / 864e5), Math.floor(ms / 36e5) % 24, Math.floor(ms / 6e4) % 60, Math.floor(ms / 1e3) % 60];
            partes.forEach(function (n, i) { numeros[i].textContent = String(n).padStart(2, '0'); });
        };
        pintar();
        setInterval(pintar, 1000);
    }

    if (!terminada && previa && revelado) {
        revelado.hidden = false;
        // En la demo se ve como el día de la final: sin la pelea.
        var pelea = panel.querySelector('.fin-pelea');
        if (pelea) pelea.hidden = true;
        var aviso = document.createElement('p');
        aviso.className = 'fin-vista-previa';
        aviso.textContent = 'DEMO · así se va a ver cuando termine la última carrera, con los puntos de hoy.';
        revelado.insertBefore(aviso, revelado.firstChild);
    }
    var visible = revelado && !revelado.hidden;

    // Con la temporada terminada (o en la demo), la página abre en la Final.
    var boton = document.querySelector('.tab-btn[onclick*="panel-final"]');
    if (boton && (terminada || previa)) {
        setTimeout(function () {
            boton.click();
            // La barra de pestañas se desplaza con animación: cuando termina,
            // se reacomoda el indicador rojo (si no, queda debajo de otra).
            setTimeout(function () { window.dispatchEvent(new Event('resize')); }, 700);
        }, 0);
    }

    // La coronación arranca recién cuando el podio se ve en pantalla. El
    // semáforo, una vez por visita; "Ver de nuevo" lo repite.
    var podio = panel.querySelector('.fin-podio');
    var campeon = panel.querySelector('.fin-campeon');
    var tabla = panel.querySelector('.fin-tabla');
    var clave = 'final-2026' + (terminada ? '' : '-demo');
    var animables = [campeon, podio, tabla].filter(Boolean);

    function revelar() {
        animables.forEach(function (n) {
            n.classList.remove('fin-oculto', 'fin-animar');
            void n.offsetWidth;
            n.classList.add('fin-animar');
        });
        if (!quieto) setTimeout(function () { confeti(podio.getAttribute('data-confeti')); }, 1800);
    }

    function coronar(conSemaforo) {
        if (quieto) { revelar(); return; }
        animables.forEach(function (n) { n.classList.remove('fin-animar'); n.classList.add('fin-oculto'); });
        if (conSemaforo) semaforo(revelar); else revelar();
    }

    window.finRepetir = function () {
        window.scrollTo({ top: panel.offsetTop - 80, behavior: quieto ? 'auto' : 'smooth' });
        coronar(true);
    };

    if (podio && visible) {
        animables.forEach(function (n) { n.classList.add('fin-oculto'); });
        var animado = false;
        var arrancar = function () {
            if (animado) return;
            animado = true;
            var vista = false;
            try { vista = !!sessionStorage.getItem(clave); sessionStorage.setItem(clave, '1'); } catch (e) { /* sin storage: semáforo siempre */ }
            coronar(!vista);
        };
        if ('IntersectionObserver' in window) {
            new IntersectionObserver(function (entradas, obs) {
                if (entradas.some(function (e) { return e.isIntersecting; })) { obs.disconnect(); arrancar(); }
            }, { threshold: 0.3 }).observe(podio);
        } else {
            arrancar();
        }
    }

    // Cinco luces rojas que se prenden de a una y se apagan, como en la largada.
    function semaforo(despues) {
        var capa = document.createElement('div');
        capa.className = 'fin-semaforo';
        var luces = document.createElement('div');
        luces.className = 'fin-luces';
        for (var i = 0; i < 5; i++) luces.appendChild(document.createElement('span'));
        var texto = document.createElement('p');
        texto.className = 'fin-semaforo-txt';
        texto.textContent = 'Temporada 2026 · la final';
        capa.appendChild(luces);
        capa.appendChild(texto);
        capa.addEventListener('click', terminar);   // tocar la saltea
        document.body.appendChild(capa);
        var focos = luces.querySelectorAll('span');
        var paso = 600;
        var reloj = [];
        for (var j = 0; j < 5; j++) {
            (function (k) { reloj.push(setTimeout(function () { focos[k].classList.add('prendida'); }, paso * (k + 1))); })(j);
        }
        reloj.push(setTimeout(function () {
            focos.forEach(function (f) { f.classList.remove('prendida'); });
            texto.textContent = '¡Y el campeón es…!';
        }, paso * 6 + 400));
        reloj.push(setTimeout(terminar, paso * 6 + 1500));
        var listo = false;
        function terminar() {
            if (listo) return;
            listo = true;
            reloj.forEach(clearTimeout);
            capa.classList.add('fin-semaforo-sale');
            setTimeout(function () { capa.remove(); }, 400);
            despues();
        }
    }

    function confeti(color) {
        var lienzo = document.createElement('canvas');
        lienzo.className = 'fin-confeti';
        lienzo.setAttribute('aria-hidden', 'true');
        document.body.appendChild(lienzo);
        var ctx = lienzo.getContext('2d');
        var dpr = window.devicePixelRatio || 1;
        var W = window.innerWidth, H = window.innerHeight;
        lienzo.width = W * dpr; lienzo.height = H * dpr;
        ctx.scale(dpr, dpr);
        var colores = [color || '#FFD700', '#FFD700', '#FFFFFF', '#E10600', color || '#FFD700'];
        var piezas = [];
        for (var i = 0; i < 160; i++) {
            piezas.push({ x: Math.random() * W, y: -20 - Math.random() * H * 0.6,
                          vx: -1.5 + Math.random() * 3, vy: 2 + Math.random() * 3,
                          r: Math.random() * Math.PI, vr: -0.2 + Math.random() * 0.4,
                          w: 6 + Math.random() * 6, h: 8 + Math.random() * 10,
                          c: colores[Math.floor(Math.random() * colores.length)] });
        }
        var fin = performance.now() + 4500;
        function cuadro(t) {
            ctx.clearRect(0, 0, W, H);
            piezas.forEach(function (p) {
                p.x += p.vx; p.y += p.vy; p.r += p.vr;
                ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r);
                ctx.fillStyle = p.c; ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h * Math.abs(Math.cos(p.r)));
                ctx.restore();
            });
            if (t < fin) requestAnimationFrame(cuadro); else lienzo.remove();
        }
        requestAnimationFrame(cuadro);
    }
})();

function finMostrar(i) {
    document.querySelectorAll('.fin-tarjeta').forEach(function (t) { t.hidden = String(t.getAttribute('data-i')) !== String(i); });
    document.querySelectorAll('.fin-chip').forEach(function (c, j) { c.classList.toggle('activo', j === i); });
    var bajar = document.getElementById('fin-bajar');
    if (bajar) bajar.hidden = false;
}

function finBajar() {
    var tarjeta = document.querySelector('.fin-tarjeta:not([hidden])');
    if (!tarjeta || typeof html2canvas === 'undefined') return;
    html2canvas(tarjeta, { backgroundColor: '#080808', scale: 2 }).then(function (lienzo) {
        var nombre = (tarjeta.querySelector('.fin-tarjeta-nombre') || {}).textContent || 'tarjeta';
        var a = document.createElement('a');
        a.download = 'mi-temporada-2026-' + nombre.trim().replace(/[^a-z0-9]+/gi, '-').toLowerCase() + '.png';
        a.href = lienzo.toDataURL('image/png');
        a.click();
    });
}

// ----- Tu temporada en historias (como Instagram: tocá a los costados) -----

function finNodo(tag, clase, texto) {
    var n = document.createElement(tag);
    if (clase) n.className = clase;
    if (texto != null) n.textContent = texto;
    return n;
}

function finHistoria(indice) {
    finMostrar(indice);
    var fuente = document.getElementById('fin-historias');
    if (!fuente) return;
    var datos = JSON.parse(fuente.textContent)[indice];
    if (!datos) return;
    var pasos = datos.pasos;
    var quieto = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var i = 0, timer = null;

    var capa = finNodo('div', 'fin-historia');
    capa.setAttribute('role', 'dialog');
    capa.setAttribute('aria-label', 'Tu temporada');
    capa.style.setProperty('--c', datos.color);
    var barras = finNodo('div', 'fin-historia-barras');
    pasos.forEach(function () { var b = finNodo('span'); b.appendChild(finNodo('i')); barras.appendChild(b); });
    var cerrar = finNodo('button', 'fin-historia-cerrar', '✕');
    cerrar.type = 'button';
    cerrar.setAttribute('aria-label', 'Cerrar');
    var nombre = finNodo('p', 'fin-historia-nombre', datos.nombre);
    var contenido = finNodo('div', 'fin-historia-contenido');
    contenido.setAttribute('aria-live', 'polite');
    var izq = finNodo('button', 'fin-historia-zona izq'); izq.type = 'button'; izq.setAttribute('aria-label', 'Anterior');
    var der = finNodo('button', 'fin-historia-zona der'); der.type = 'button'; der.setAttribute('aria-label', 'Siguiente');
    [barras, cerrar, nombre, contenido, izq, der].forEach(function (n) { capa.appendChild(n); });

    function salir() { clearTimeout(timer); capa.remove(); document.removeEventListener('keydown', teclas); }
    function teclas(e) { if (e.key === 'Escape') salir(); if (e.key === 'ArrowRight') ir(i + 1); if (e.key === 'ArrowLeft') ir(i - 1); }
    cerrar.addEventListener('click', salir);
    izq.addEventListener('click', function () { ir(i - 1); });
    der.addEventListener('click', function () { ir(i + 1); });
    document.addEventListener('keydown', teclas);

    function ir(n) {
        clearTimeout(timer);
        i = Math.max(0, Math.min(pasos.length - 1, n));
        Array.prototype.forEach.call(barras.children, function (b, k) { b.className = k < i ? 'vista' : k === i ? 'actual' : ''; });
        var p = pasos[i];
        var ultima = i === pasos.length - 1;
        while (contenido.firstChild) contenido.removeChild(contenido.firstChild);
        contenido.appendChild(finNodo('small', 'fin-historia-titulo', p.titulo));
        contenido.appendChild(finNodo('b', 'fin-historia-grande', p.grande));
        contenido.appendChild(finNodo('p', 'fin-historia-chico', p.chico));
        if (ultima) {
            var bajar = finNodo('button', 'fin-historia-bajar', 'Bajar / compartir');
            bajar.type = 'button';
            bajar.addEventListener('click', function () { finImagen(datos); });
            contenido.appendChild(bajar);
        }
        contenido.classList.remove('entra'); void contenido.offsetWidth; contenido.classList.add('entra');
        if (!ultima && !quieto) timer = setTimeout(function () { ir(i + 1); }, 4500);
    }
    document.body.appendChild(capa);
    ir(0);
    cerrar.focus();
}

// La temporada como imagen de 1080×1350, para mandar al grupo.
function finImagen(datos) {
    var listo = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
    listo.then(function () {
        var W = 1080, H = 1350;
        var lienzo = document.createElement('canvas');
        lienzo.width = W; lienzo.height = H;
        var c = lienzo.getContext('2d');
        var fuente = function (peso, tam, it) { return (it || '') + ' ' + peso + ' ' + tam + 'px "Barlow Condensed", "Arial Narrow", sans-serif'; };
        var pasos = datos.pasos;
        c.fillStyle = '#0E0E12'; c.fillRect(0, 0, W, H);
        c.fillStyle = '#E10600';
        c.beginPath(); c.moveTo(0, 0); c.lineTo(W, 0); c.lineTo(W, 220); c.lineTo(0, 280); c.closePath(); c.fill();
        c.fillStyle = '#FFFFFF';
        c.font = fuente(600, 36); c.fillText('TORNEO FAMILIAR F1', 70, 95);
        c.font = fuente(800, 100, 'italic'); c.fillText('MI TEMPORADA 2026', 70, 195);
        c.fillStyle = datos.color; c.fillRect(70, 340, 16, 120);
        c.fillStyle = '#FFFFFF'; c.font = fuente(800, 100, 'italic'); c.fillText(datos.nombre.toUpperCase(), 110, 440, W - 70 - 110);
        var puesto = pasos[0];
        c.font = fuente(800, 160, 'italic'); c.fillText(puesto.grande, 70, 640);
        c.font = fuente(600, 44); c.fillStyle = '#A6A6B5'; c.fillText(puesto.chico, 330, 615, W - 70 - 330);
        var y = 760;
        pasos.slice(1).filter(function (p) { return p.clave !== 'premios'; }).slice(0, 4).forEach(function (p) {
            c.fillStyle = '#1E1E28'; c.fillRect(70, y - 62, W - 140, 96);
            c.fillStyle = '#A6A6B5'; c.font = fuente(700, 30); c.fillText(p.titulo, 100, y - 18);
            c.fillStyle = '#FFFFFF'; c.font = fuente(800, 44); c.fillText(String(p.grande).toUpperCase().slice(0, 22), 100, y + 24);
            c.fillStyle = '#A6A6B5'; c.font = fuente(600, 30); c.fillText(p.chico, 560, y + 24, W - 70 - 30 - 560);
            y += 112;
        });
        var premios = pasos.filter(function (p) { return p.clave === 'premios'; })[0];
        c.font = '64px sans-serif'; c.fillStyle = '#FFFFFF'; c.fillText(premios ? premios.grande : '', 70, H - 70);
        c.font = fuente(600, 30); c.fillStyle = '#A6A6B5'; c.fillText('F1 Predictions · 2026', W - 330, H - 80);

        lienzo.toBlob(function (blob) {
            var nombreArchivo = 'mi-temporada-2026-' + datos.nombre.replace(/[^a-z0-9]+/gi, '-').toLowerCase() + '.png';
            var archivo = typeof File === 'function' ? new File([blob], nombreArchivo, { type: 'image/png' }) : null;
            var bajar = function () {
                var url = URL.createObjectURL(blob);
                var a = document.createElement('a');
                a.href = url; a.download = nombreArchivo;
                document.body.appendChild(a); a.click(); a.remove();
                setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
            };
            if (archivo && navigator.canShare && navigator.canShare({ files: [archivo] })) {
                navigator.share({ files: [archivo], title: 'Mi temporada' }).catch(bajar);
            } else {
                bajar();
            }
        }, 'image/png');
    });
}
