"""Route results section of the Pi mission page."""

ROUTES = '''<section id="routes">
<style>
#routes { background:#202830; padding:1rem; border-radius:.7rem; margin:1rem 0 }
#routes h2 { margin:0 0 .6rem }
#routes details { background:#17202a; margin:.55rem 0; padding:.65rem .8rem }
#routes summary { display:flex; flex-wrap:wrap; gap:.3rem 1rem; align-items:baseline }
#routes summary::before { content:'▸' } #routes details[open]>summary::before { content:'▾' }
#routes .meta { color:#aebbc7; font-weight:400; font-size:.92rem }
#routes h3 { margin:1rem 0 .5rem; font-size:1.02rem }
#routes .pair { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:.7rem }
#routes figure { margin:0 } #routes figcaption { display:block }
#routes figcaption b { display:block; overflow-wrap:anywhere }
#routes figcaption span { color:#aebbc7; font-size:.86rem }
#routes .wait { display:grid; place-items:center; aspect-ratio:4/3; color:#aebbc7; padding:1rem; text-align:center }
#routes .delete { padding:.5rem .8rem; margin-top:.9rem; border:0; border-radius:.4rem; cursor:pointer; background:#8f2f31; color:white }
@media (max-width:560px) { #routes .pair { grid-template-columns:1fr } }
</style>
<h2>Kết quả theo tuyến</h2>
<p id="routes-empty" class="meta">Đang tải danh sách tuyến…</p>
<div id="route-list"></div>
<p id="routes-reply" role="status"></p>
</section>
<script>
(()=>{
  const list=document.getElementById('route-list'), empty=document.getElementById('routes-empty'), nodes=new Map();
  const states={RUNNING:'Đang chạy',COMPLETED:'Hoàn tất',FAULT_STOP:'Dừng do lỗi',ABORTED:'Đã hủy',INTERRUPTED:'Bị ngắt'};
  const make=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  const stamp=iso=>{const [d,t]=iso.split('T');const [y,m,a]=d.split('-');return `Tuyến ${a}/${m}/${y} ${t.slice(0,8)}`;};
  async function load(id){
    const item=nodes.get(id), version=item.updated;
    try{
      const r=await fetch(`/routes/${id}.json`,{cache:'no-store',signal:AbortSignal.timeout(4000)});
      if(!r.ok)throw Error();
      const data=await r.json(), body=document.createDocumentFragment();
      for(const s of data.stations){
        body.append(make('h3',`Trạm ${Number(s.station.slice(1))}`));
        const pair=make('div',null,'pair');
        for(const image of s.images){
          const figure=make('figure'), caption=make('figcaption');
          if(image.image){
            const img=make('img');img.loading='lazy';img.alt=`Trạm ${s.station}, pan ${image.pan} độ`;
            img.src=`/routes/${id}/${image.image}?v=${encodeURIComponent(data.updated)}`;figure.append(img);
          }else figure.append(make('div',image.state==='ERROR'?'Không phân tích được ảnh này':'Đang chờ phân tích','wait'));
          if(image.image)caption.append(make('b',image.simulated?'Simulated: Healthy':image.names.join(', ')||'No detection'));
          caption.append(make('span',`Pan ${image.pan}°`));figure.append(caption);pair.append(figure);
        }
        body.append(pair);
      }
      const remove=make('button','Xóa tuyến này','delete');remove.type='button';
      remove.onclick=()=>erase(id,item.title);body.append(remove);
      item.body.replaceChildren(body);item.loaded=version;
    }catch(e){item.body.replaceChildren(make('p','Không tải được kết quả. Đang thử lại…','meta'));item.loaded=null;}
  }
  async function erase(id,title){
    if(!confirm(`Xóa hẳn ${title} cùng toàn bộ ảnh? Không thể khôi phục.`))return;
    const reply=document.getElementById('routes-reply');
    try{
      const r=await fetch('/mission/command',{method:'POST',headers:{'Content-Type':'application/json','X-Mission-Token':token()},
        body:JSON.stringify({command:'DELETE_ROUTE',route:id})});
      reply.textContent=(await r.json()).message;
    }catch(e){reply.textContent='Mất kết nối với bộ điều khiển Pi.';}
    poll(false);
  }
  async function poll(again=true){
    try{
      const r=await fetch('/routes.json',{cache:'no-store',signal:AbortSignal.timeout(4000)});
      if(!r.ok)throw Error();
      const routes=await r.json(), seen=new Set(routes.map(v=>v.id));
      for(const [id,item] of nodes)if(!seen.has(id)){item.box.remove();nodes.delete(id);}
      routes.forEach((route,index)=>{
        let item=nodes.get(route.id);
        if(!item){
          const box=make('details'),head=make('summary'),title=stamp(route.started_at),meta=make('span',null,'meta'),body=make('div');
          head.append(make('span',title),meta);box.append(head,body);item={box,meta,body,title,loaded:null};nodes.set(route.id,item);
          box.addEventListener('toggle',()=>{if(box.open&&item.loaded!==item.updated)load(route.id);});
        }
        item.updated=route.updated;
        item.meta.textContent=`${states[route.status]||route.status} · ${route.stations} trạm · ${route.images} ảnh`;
        if(list.children[index]!==item.box)list.insertBefore(item.box,list.children[index]||null);
        if(item.box.open&&item.loaded!==item.updated)load(route.id);
      });
      empty.hidden=routes.length>0;empty.textContent='Chưa có tuyến nào. Tuyến xuất hiện sau khi chụp ảnh đầu tiên.';
    }catch(e){empty.hidden=nodes.size>0;empty.textContent='Không tải được danh sách tuyến.';}
    if(again)setTimeout(poll,3000);
  }
  poll();
})();
</script>'''
