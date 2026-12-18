(function(){ var f=document.getElementById('convenio'); if(!f) return;
  f.addEventListener('submit',function(e){ e.preventDefault(); var d=new FormData(f), v=function(k){ return (d.get(k)||'').trim(); };
    var t='Hola WorldPeak, quiero hacer un convenio:\n• Establecimiento: '+(v('negocio')||'—')+' ('+v('tipo')+')'+(v('ciudad')?'\n• Ciudad: '+v('ciudad'):'')+(v('contacto')?'\n• Contacto: '+v('contacto'):'')+(v('tel')?'\n• Teléfono: '+v('tel'):'')+(v('msj')?'\n• Mensaje: '+v('msj'):'');
    window.open('https://wa.me/573145689177?text='+encodeURIComponent(t),'_blank'); });
})();

(function(){
  var m=document.getElementById('waElige');
  document.querySelectorAll('[data-wa]').forEach(function(a){ a.addEventListener('click',function(e){ e.preventDefault(); var txt=a.dataset.wa;
    m.querySelectorAll('[data-num]').forEach(function(b){ b.href='https://wa.me/'+b.dataset.num+'?text='+encodeURIComponent(txt); }); m.classList.add('on'); }); });
  m.addEventListener('click',function(e){ if(e.target===m||e.target.classList.contains('wa-x')||e.target.dataset.num) m.classList.remove('on'); });
  addEventListener('keydown',function(e){ if(e.key==='Escape') m.classList.remove('on'); });
})();

(function(){
  var nav = document.getElementById('nav'), flot = document.getElementById('flotante');
  var portada = document.getElementById('inicio');
  function alScroll(){
    var y = window.scrollY || 0, h = portada ? portada.offsetHeight : 600;
    nav.classList.toggle('solida', y > h - 90);
    flot.classList.toggle('ver', y > Math.min(h * 0.6, 500));
  }
  window.addEventListener('scroll', alScroll, {passive:true}); alScroll();

  // La marca grande del pie ocupa justo el ancho disponible.
  var gig = document.querySelector('.marca-gigante');
  function ajustar(){
    if (!gig) return;
    var t = gig.firstElementChild; gig.style.display = ''; gig.style.fontSize = '100px';
    var r = gig.clientWidth / Math.max(t.offsetWidth, 1);
    var px = Math.min(220, Math.floor(100 * r * 0.95));
    gig.style.fontSize = px + 'px';
    gig.style.display = px < 44 ? 'none' : '';   // nombres muy largos en celular: mejor sin ella
  }
  ajustar(); window.addEventListener('resize', ajustar);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(ajustar);
  window.addEventListener('load', ajustar);

  var btn = nav.querySelector('.menu');
  btn.addEventListener('click', function(){
    var a = nav.classList.toggle('abierto'); btn.setAttribute('aria-expanded', a ? 'true' : 'false');
  });
  nav.querySelectorAll('.links a').forEach(function(a){ a.addEventListener('click', function(){ nav.classList.remove('abierto'); btn.setAttribute('aria-expanded','false'); }); });

  var els = document.querySelectorAll('.rv');
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function(ents){
      ents.forEach(function(e){ if (e.isIntersecting){ e.target.classList.add('in'); io.unobserve(e.target); } });
    }, {rootMargin:'0px 0px -8% 0px', threshold:0.08});
    els.forEach(function(el){ io.observe(el); });
  } else { els.forEach(function(el){ el.classList.add('in'); }); }

  var f = document.getElementById('formulario'), res = document.getElementById('resumen');
  function fecha(v){ if(!v) return ''; var p=v.split('-'); return p[2]+'/'+p[1]+'/'+p[0]; }
  function leer(){ var d=new FormData(f); return {n:(d.get('nombre')||'').trim(), dest:d.get('destino'), s:d.get('salida'), r:d.get('regreso'),
    a:+d.get('adultos')||0, k:+d.get('ninos')||0, pre:d.get('presupuesto'), ex:d.get('experiencia')||'', m:(d.get('mensaje')||'').trim()}; }
  function pintar(){ var x=leer(), noches='';
    if(x.s&&x.r){ var dn=Math.round((new Date(x.r)-new Date(x.s))/864e5); if(dn>0) noches=' · '+dn+(dn===1?' noche':' noches'); }
    var v=x.a+x.k; res.innerHTML='<b>'+x.dest+'</b>'+(x.s?' · '+fecha(x.s)+(x.r?' al '+fecha(x.r):''):'')+noches+' · '+v+(v===1?' viajero':' viajeros'); }
  f.querySelectorAll('.contador button').forEach(function(b){ b.addEventListener('click', function(){
    var i=b.parentNode.querySelector('input'), v=(+i.value||0)+(+b.dataset.paso); i.value=Math.max(+i.min||0, Math.min(+i.max||99, v)); pintar(); }); });
  f.addEventListener('input', pintar); f.addEventListener('change', pintar); pintar();
  f.addEventListener('submit', function(ev){
    ev.preventDefault(); var x=leer();
    var txt='Hola WorldPeak, quiero cotizar un viaje:\n• Destino: '+x.dest+(x.s?'\n• Salida: '+fecha(x.s):'')+(x.r?'\n• Regreso: '+fecha(x.r):'')+
      '\n• Viajeros: '+x.a+' adulto(s)'+(x.k?' y '+x.k+' niño(s)':'')+'\n• Presupuesto por persona: '+x.pre+(x.ex?'\n• Tipo de experiencia: '+x.ex:'')+(x.m?'\n• Comentarios: '+x.m:'')+(x.n?'\nMi nombre es '+x.n+'.':'');
    window.open('https://wa.me/'+(f.wa.value||'573234972854')+'?text='+encodeURIComponent(txt), '_blank');
  });
})();

(function(){
var red=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
// cifras que cuentan
document.querySelectorAll('.cifras-wp b[data-hasta]').forEach(function(b){ if(red) return; var fin=+b.dataset.hasta, pre=b.dataset.pre||''; b.textContent=pre+'0';
  var io=new IntersectionObserver(function(e){ if(!e[0].isIntersecting) return; io.disconnect(); var t0=null;
    function paso(ts){ if(!t0) t0=ts; var p=Math.min((ts-t0)/1600,1), v=Math.round(fin*(1-Math.pow(1-p,3))); b.textContent=pre+v.toLocaleString('es-CO'); if(p<1) requestAnimationFrame(paso); }
    requestAnimationFrame(paso); },{threshold:.6}); io.observe(b); });
// portada con profundidad al bajar
var pf=document.querySelector('.portada .foto');
if(pf && !red) addEventListener('scroll',function(){ var y=scrollY; if(y<innerHeight) pf.style.setProperty('--hy',(y*.3)+'px'); },{passive:true});
// luz que sigue el mouse en las tarjetas
document.querySelectorAll('.tarjeta').forEach(function(c){ c.addEventListener('pointermove',function(e){ var r=c.getBoundingClientRect(); c.style.setProperty('--mx',(e.clientX-r.left)+'px'); c.style.setProperty('--my',(e.clientY-r.top)+'px'); }); });
// pulso al tocar razones y pasos
document.querySelectorAll('.razon,.paso').forEach(function(c){ c.addEventListener('click',function(){ c.classList.remove('pulso'); void c.offsetWidth; c.classList.add('pulso'); }); });
// foto de "Quiénes somos" en grande
var v=document.getElementById('visor'), vi=v.querySelector('img');
document.querySelectorAll('.nos .foto img').forEach(function(i){ i.addEventListener('click',function(){ vi.src=i.currentSrc.replace(/w=\d+/,'w=1800'); v.classList.add('on'); }); });
v.addEventListener('click',function(){ v.classList.remove('on'); }); addEventListener('keydown',function(e){ if(e.key==='Escape') v.classList.remove('on'); });
})();

(function(){
  var b=document.getElementById('iaBoton'), p=document.getElementById('iaPanel'), ms=document.getElementById('iaMsgs'),
      fo=document.getElementById('iaForm'), tx=document.getElementById('iaTxt'), sug=document.getElementById('iaSug'), hist=[], ocupado=false;
  var ses=''; try{ ses=sessionStorage.getItem('wpSes')||''; if(!ses){ ses=(crypto.randomUUID?crypto.randomUUID():(Date.now().toString(36)+Math.random().toString(36).slice(2))).replace(/[^A-Za-z0-9-]/g,'').slice(0,36); sessionStorage.setItem('wpSes',ses);} }catch(e){ ses=Date.now().toString(36)+Math.random().toString(36).slice(2); }
  function burbuja(t,quien){ var d=document.createElement('div'); d.className='ia-m '+quien; d.textContent=t; ms.appendChild(d); ms.scrollTop=ms.scrollHeight; return d; }
  var autT='';
  function aut(){ if(autT) return autT; try{ return localStorage.getItem('wpkDatos')||''; }catch(e){ return ''; } }
  function bloquear(si){ tx.disabled=si; fo.querySelector('button').disabled=si; sug.style.display=si?'none':''; }
  function saludo(){ burbuja('¡Hola! Soy el asesor de WorldPeak. ¿A dónde le gustaría viajar? Le cuento de nuestros planes, precios y fechas.','bot'); }
  function inicio(){ if(aut()){ saludo(); return; } bloquear(true);
    var d=document.createElement('div'); d.className='ia-m bot ia-aut';
    var q=document.createElement('p'); q.append('¿Autorizas a WORLDPEAK TRAVEL AGENCY S.A.S. para recolectar, almacenar, utilizar y tratar tus datos personales con el fin de gestionar tus solicitudes, cotizaciones, reservas y servicios turísticos, de acuerdo con nuestra ');
    var a=document.createElement('a'); a.href='https://worldpeaktravel.com/politica-de-datos/'; a.target='_blank'; a.rel='noopener'; a.textContent='Política de Tratamiento de Datos Personales'; q.append(a,'?');
    var n=document.createElement('small'); n.textContent='Al responder SÍ, declaras que conoces y aceptas dicha política.';
    var bs=document.createElement('div'); bs.className='ia-aut-bot';
    var si=document.createElement('button'); si.type='button'; si.textContent='Sí, autorizo';
    var no=document.createElement('button'); no.type='button'; no.className='no'; no.textContent='No';
    bs.append(si,no); d.append(q,n,bs); ms.appendChild(d); ms.scrollTop=ms.scrollHeight;
    si.addEventListener('click',function(){ autT=new Date().toISOString(); try{ localStorage.setItem('wpkDatos',autT); }catch(e){} bs.remove(); burbuja('Sí, autorizo','yo'); bloquear(false); saludo(); tx.focus(); });
    no.addEventListener('click',function(){ bs.remove(); burbuja('No','yo'); burbuja('Entendido. Sin tu autorización no podemos atenderte por este chat. Escríbenos al WhatsApp 323 497 2854 y con gusto te ayudamos.','bot'); });
  }
  function abrir(){ p.classList.add('on'); b.setAttribute('aria-expanded','true'); if(!ms.children.length) inicio(); setTimeout(function(){tx.focus()},200); }
  b.addEventListener('click',function(){ p.classList.contains('on')?(p.classList.remove('on'),b.setAttribute('aria-expanded','false')):abrir(); });
  document.getElementById('iaCerrar').addEventListener('click',function(){ p.classList.remove('on'); b.setAttribute('aria-expanded','false'); });
  function enviar(t){ t=(t||'').trim(); if(!t||ocupado||!aut()) return; sug.style.display='none'; burbuja(t,'yo'); hist.push({rol:'user',texto:t}); tx.value='';
    ocupado=true; var e=burbuja('Escribiendo…','bot esc');
    fetch(WPK.chat,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mensajes:hist,contexto:'muestra:worldpeak',sesion:ses,autorizo_datos:aut()})})
      .then(function(r){return r.json()}).then(function(j){ e.remove(); var r=j.respuesta||j.error||'No pude responder. Escríbanos al WhatsApp 323 497 2854.'; burbuja(r,'bot'); if(j.respuesta) hist.push({rol:'assistant',texto:r}); })
      .catch(function(){ e.remove(); burbuja('No pude conectarme. Escríbanos al WhatsApp 323 497 2854.','bot'); })
      .finally(function(){ ocupado=false; }); }
  fo.addEventListener('submit',function(ev){ ev.preventDefault(); enviar(tx.value); });
  sug.querySelectorAll('button').forEach(function(x){ x.addEventListener('click',function(){ enviar(x.textContent); }); });
})();

(function(){
  var fondo=document.getElementById('wpFondo'), cont=document.getElementById('wpCont'), modal=fondo.querySelector('.wp-modal'), ultimo=null;
  document.querySelectorAll('[data-wtab]').forEach(function(b){ b.addEventListener('click',function(){
    document.querySelectorAll('[data-wtab]').forEach(function(x){ x.classList.toggle('on',x===b); x.setAttribute('aria-selected',x===b); });
    document.querySelectorAll('.wp-plan').forEach(function(a){ var t=a.getAttribute('data-tipo'); a.hidden=!(t==='todos'||t===b.getAttribute('data-wtab')); });
  }); });
  function abrir(id,origen){ var t=document.getElementById('wp-det-'+id); if(!t) return; ultimo=origen; cont.innerHTML=''; cont.appendChild(t.content.cloneNode(true));
    fondo.hidden=false; document.body.classList.add('wp-abierto'); fondo.scrollTop=0; modal.focus(); }
  function cerrar(){ fondo.hidden=true; document.body.classList.remove('wp-abierto'); if(ultimo) ultimo.focus(); }
  document.querySelectorAll('[data-plan]').forEach(function(b){ b.addEventListener('click',function(){ abrir(b.getAttribute('data-plan'),b); }); });
  fondo.addEventListener('click',function(e){ if(e.target===fondo||e.target.classList.contains('wp-x')) cerrar(); });
  document.addEventListener('keydown',function(e){ if(e.key==='Escape'&&!fondo.hidden) cerrar(); });
  document.addEventListener('click',function(e){ var a=e.target.closest('[data-cotiza]'); if(!a) return; e.preventDefault();
    var f=document.getElementById('formulario'), sel=f.querySelector('[name=destino]'), plan=a.getAttribute('data-cotiza');
    [].some.call(sel.options,function(o){ if(o.text===plan){ sel.value=o.value; return true; } }) || (sel.value='Otro destino');
    if(sel.value==='Otro destino' && plan!=='Otro destino'){ var m=f.querySelector('[name=mensaje]'); if(m && m.value.indexOf(plan)<0) m.value=('Plan: '+plan+'. '+m.value).trim(); }
    sel.dispatchEvent(new Event('change',{bubbles:true}));
    if(!fondo.hidden) cerrar();
    f.scrollIntoView({behavior:'smooth',block:'start'}); setTimeout(function(){ var n=f.querySelector('[name=nombre]'); n&&n.focus({preventScroll:true}); },600);
  });
})();

/* WordPress: salidas vencidas fuera del detalle y destinos del cotizador al día */
(function(){
  var hoy = new Date(); hoy.setHours(0,0,0,0);
  function vencida(el){ var f = el.getAttribute('data-fecha'); return f && new Date(f + 'T00:00:00') < hoy; }
  function limpiar(raiz){
    raiz.querySelectorAll('[data-fecha]').forEach(function(el){ if (vencida(el)) el.remove(); });
    raiz.querySelectorAll('.wp-salida').forEach(function(s){
      var tb = s.querySelector('tbody'); if (tb && !tb.querySelector('tr')) s.remove();
      var ch = s.querySelector('.wp-chips'); if (ch && !ch.children.length) s.remove();
    });
  }
  document.querySelectorAll('template[id^="wp-det-"]').forEach(function(t){ limpiar(t.content); });
  var sel = document.querySelector('#formulario [name=destino]');
  if (sel) {
    var otro = [].filter.call(sel.options, function(o){ return o.text === 'Otro destino'; })[0];
    var hay = [].map.call(sel.options, function(o){ return o.text; });
    document.querySelectorAll('.wp-plan:not(.wp-medida) h3').forEach(function(h){
      var n = h.textContent.trim(); if (hay.indexOf(n) < 0) { var o = document.createElement('option'); o.text = n; sel.insertBefore(o, otro || null); }
    });
  }
})();
