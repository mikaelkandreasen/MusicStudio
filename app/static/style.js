/* © SAEM – se LICENSE-DESIGN.md. Sætter stilen (Leg, Studio, Pro) og Ro-valget FØR siden tegnes.
   Stilen følger profilen. Browseren husker den sidst brugte, så siden ikke blinker.
   Stil er udseende, ikke adgang: hvad en profil må, bestemmer en voksen under Admin. */
(function(){
  var AGE={leg:'kids',studio:'tween',pro:'teen'};
  function get(k){try{return localStorage.getItem(k)||'';}catch(e){return '';}}
  function put(k,v){try{if(v) localStorage.setItem(k,v); else localStorage.removeItem(k);}catch(e){}}
  function apply(){
    var el=document.documentElement,s=get('saem_style'),a=AGE[s],c=get('saem_accent');
    if(a&&get('studio_profile_set')) el.dataset.age=a; else delete el.dataset.age;
    if(c&&a) el.dataset.accent=c; else delete el.dataset.accent;
    if(get('saem_calm')==='1') el.dataset.calm='1'; else delete el.dataset.calm;
  }
  apply();
  window.studioStyle={
    names:{'':'Klassisk',leg:'Leg',studio:'Studio',pro:'Pro'},
    get:function(){return AGE[get('saem_style')]?get('saem_style'):'';},
    set:function(s){put('saem_style',s); apply();},
    /* ingen profil valgt: vis det almindelige udseende */
    clear:function(){put('studio_profile_set',''); apply();},
    use:function(s){put('studio_profile_set','1'); put('saem_style',s||''); apply();},
    accent:function(c){put('saem_accent',c); apply();},
    calm:function(on){put('saem_calm',on?'1':''); apply();},
    isCalm:function(){return get('saem_calm')==='1';},
    accentOf:function(){return get('saem_accent');}
  };
})();
