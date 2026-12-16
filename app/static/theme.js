/* © SAEM – se LICENSE.md. Sætter lys/mørk tilstand FØR siden tegnes (ingen blink).
   Valg: 'system' (følger enheden), 'light' eller 'dark'. Gemmes i browseren. */
(function(){
  var K='saem_theme';
  function apply(t){var d=document.documentElement; if(t==='light'||t==='dark') d.dataset.theme=t; else delete d.dataset.theme;}
  try{apply(localStorage.getItem(K));}catch(e){}
  window.saemTheme={
    get:function(){try{return localStorage.getItem(K)||'system';}catch(e){return 'system';}},
    set:function(t){try{if(t==='system') localStorage.removeItem(K); else localStorage.setItem(K,t);}catch(e){} apply(t);},
    next:function(){var o=['system','light','dark'],c=this.get(),n=o[(o.indexOf(c)+1)%3]; this.set(n); return n;}
  };
  /* Knapper med data-theme-toggle skifter tilstand og viser valget på dansk */
  document.addEventListener('DOMContentLoaded',function(){
    var L={system:'Tema: system',light:'Tema: lys',dark:'Tema: mørk'};
    document.querySelectorAll('[data-theme-toggle]').forEach(function(b){
      b.textContent=L[window.saemTheme.get()];
      b.addEventListener('click',function(){b.textContent=L[window.saemTheme.next()];});
    });
  });
})();
