"""Station inspection section of the Pi mission page."""

INSPECT = '''<section id="inspect">
<style>
#inspect { background:#202830; padding:1rem; border-radius:.7rem; margin:1rem 0 }
#inspect h2 { margin:0 0 .4rem }
#inspect p { margin:.4rem 0 }
#inspect .row { display:flex; flex-wrap:wrap; gap:.5rem; margin:.7rem 0 }
#inspect button { min-height:44px; padding:.6rem .9rem; border:0; border-radius:.4rem; cursor:pointer; background:#3478c9; color:white; font:inherit }
#inspect button.quiet { background:#3a4753 }
#inspect button:disabled { opacity:.45; cursor:not-allowed }
#inspect-live { display:grid; grid-template-columns:minmax(0,3fr) minmax(14rem,2fr); gap:1rem; margin-top:.8rem }
#inspect-live[hidden] { display:none }
#plant { width:100%; aspect-ratio:4/3; object-fit:contain; background:#050709; border-radius:.5rem }
#inspect label { display:block; margin:.3rem 0 .2rem }
#inspect output { font-weight:650; font-variant-numeric:tabular-nums }
#inspect input[type=range] { width:100%; height:34px; accent-color:#5b9be6 }
@media (max-width:760px) { #inspect-live { grid-template-columns:1fr } }
</style>
<h2>Kiểm tra từng trạm</h2>
<p id="inspect-state" role="status">Đang đọc trạng thái…</p>
<div class="row" id="inspect-stations" role="group" aria-label="Chọn trạm"></div>
<div id="inspect-live" hidden>
  <div><img id="plant" alt="Hình trực tiếp từ camera chụp cây"><p id="plant-state" role="status"></p></div>
  <div>
    <label for="pan">Pan: <output id="pan-value">0</output>°</label>
    <input id="pan" type="range" min="0" max="180" step="5" value="0">
    <div class="row"><button class="quiet" type="button" data-axis="pan" data-step="-15">−15°</button><button class="quiet" type="button" data-axis="pan" data-step="15">+15°</button></div>
    <label for="lift">Độ cao Z: <output id="lift-value">130</output> mm</label>
    <input id="lift" type="range" min="0" max="150" step="5" value="130">
    <div class="row"><button class="quiet" type="button" data-axis="lift" data-step="-10">−10 mm</button><button class="quiet" type="button" data-axis="lift" data-step="10">+10 mm</button></div>
    <p id="pose-state" role="status"></p>
    <button id="go-home" type="button">Xong, cho xe về START</button>
  </div>
</div>
</section>
<script>
(()=>{
  const el=id=>document.getElementById(id), stations=el('inspect-stations'), live=el('inspect-live'), plant=el('plant');
  const pan=el('pan'), lift=el('lift'), buttons=[];
  let active=false, synced=false, sending=null, loaded=0, busy=false;
  async function send(body){
    const reply=el('mission-reply');
    try{
      const r=await fetch('/mission/command',{method:'POST',headers:{'Content-Type':'application/json','X-Mission-Token':token()},body:JSON.stringify(body)});
      const data=await r.json();reply.textContent=data.message;
      if(!r.ok)el('inspect-state').textContent=data.message;
      return r.ok;
    }catch(e){el('inspect-state').textContent='Mất kết nối với bộ điều khiển Pi.';return false;}
  }
  for(let n=1;n<=6;n++){
    const b=document.createElement('button');b.type='button';b.textContent='Trạm '+n;b.disabled=true;
    b.onclick=()=>{if(confirm(`Cho xe chạy tới trạm ${n}? Đường chạy đã trống chưa?`))send({command:'GOTO',station:n,z:Number(el('scan-z').value)});};
    stations.append(b);buttons.push(b);
  }
  const show=()=>{el('pan-value').textContent=pan.value;el('lift-value').textContent=lift.value;};
  // Wait until the slider rests, so that dragging does not queue many moves.
  const pose=()=>{show();clearTimeout(sending);sending=setTimeout(()=>{sending=null;send({command:'PTZ_POSE',pan:Number(pan.value),z:Number(lift.value)});},350);};
  pan.oninput=lift.oninput=show;pan.onchange=lift.onchange=pose;
  for(const b of document.querySelectorAll('#inspect [data-step]'))b.onclick=()=>{const s=el(b.dataset.axis);s.value=Number(s.value)+Number(b.dataset.step);pose();};
  el('go-home').onclick=()=>{if(confirm('Xe sẽ chạy tiếp qua END rồi về START. Đường chạy đã trống chưa?'))send({command:'GO_HOME'});};
  function picture(){
    if(!active||busy)return;
    busy=true;
    const next=new Image();
    next.onload=()=>{plant.src=next.src;loaded=Date.now();busy=false;setTimeout(picture,60);};
    next.onerror=()=>{busy=false;setTimeout(picture,500);};
    next.src='/plant.jpg?t='+Date.now();
  }
  window.showInspection=data=>{
    const info=data.inspection||{}, state=data.mission_state, here=state==='INSPECTING', ptz=data.station_ptz||{};
    const idle=state==='IDLE', number=Number((data.station_id||'S0').slice(1));
    buttons.forEach((b,i)=>{b.disabled=here?info.leaving||!(info.next||[]).includes(i+1):!idle||!!data.start_blocker;});
    if(here&&!active){active=true;synced=false;loaded=0;plant.removeAttribute('src');picture();}
    if(!here&&active){active=false;plant.removeAttribute('src');}
    live.hidden=!here;
    let text;
    if(here)text=info.leaving?`Đang cất camera để rời trạm ${number}…`:`Xe đang dừng ở trạm ${number}. Chỉnh góc nhìn, hoặc chọn trạm phía trước.`;
    else if(idle)text=data.start_blocker?'Chưa thể chạy: '+data.start_blocker:'Xe đang ở START. Chọn trạm muốn xem.';
    else if(info.active)text=info.target?`Xe đang chạy tới trạm ${info.target}.`:'Xe đang chạy về START.';
    else text='Dùng được khi xe đã chạy xong tuyến và về START.';
    el('inspect-state').textContent=text;
    if(!here)return;
    if(!synced&&ptz.pan!=null&&ptz.z!=null){pan.value=ptz.pan;lift.value=ptz.z;show();synced=true;}
    pan.disabled=lift.disabled=!!info.leaving;
    for(const b of document.querySelectorAll('#inspect [data-step]'))b.disabled=!!info.leaving;
    el('go-home').disabled=!!info.leaving;
    el('pose-state').textContent=(info.moving?'Camera đang di chuyển. ':'Camera đứng yên. ')+(ptz.pan!=null?`Vị trí: Pan ${Math.round(ptz.pan)}°, Z ${Math.round(ptz.z)} mm.`:'');
    el('plant-state').textContent=Date.now()-loaded<3000?'Hình trực tiếp từ camera chụp cây.':'Đang chờ hình từ camera chụp cây…';
  };
})();
</script>'''
