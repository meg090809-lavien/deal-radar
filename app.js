{
const CITIES=["基隆市","臺北市","新北市","桃園市","新竹市","新竹縣","苗栗縣","臺中市","彰化縣","南投縣","雲林縣","嘉義市","嘉義縣","臺南市","高雄市","屏東縣","宜蘭縣","花蓮縣","臺東縣","澎湖縣","金門縣","連江縣"];
const LS="dealradar.v1";
const $=i=>document.getElementById(i);
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pad=n=>String(n).padStart(2,"0");
const today=()=>{const d=new Date();return d.getFullYear()+"-"+pad(d.getMonth()+1)+"-"+pad(d.getDate())};
const dayNum=s=>{const m=/^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(s||"");return m?new Date(+m[1],m[2]-1,+m[3]).getTime():null};
const ago=iso=>{const m=Math.round((Date.now()-new Date(iso))/60000);return m<1?"剛剛":m<60?m+" 分鐘前":m<1440?Math.round(m/60)+" 小時前":Math.round(m/1440)+" 天前"};
const grams=t=>{t=String(t).toLowerCase().replace(/[^\p{L}\p{N}]+/gu,"");const g=new Set();for(let i=0;i<t.length-1;i++)g.add(t.slice(i,i+2));return g};
const similar=(a,b)=>{let n=0;for(const x of a)if(b.has(x))n++;return n/Math.max(1,Math.min(a.size,b.size))>=0.45};
const normCity=c=>String(c||"").replace(/台/g,"臺");

let TYPES=[],STORES={},data={},updatedAt=null,loadError=false;
let cData={},cUpdated=null,cStore="";
const WAYS={mcd:"麥當勞 APP 的「優惠券」",kfc:'<a href="https://www.kfcclub.com.tw/Coupon" target="_blank" rel="noopener">肯德基官網優惠券專區 ↗</a>',mos:"摩斯 APP",lemon:"樂檸漢堡 LINE 官方帳號",bk:"漢堡王 APP",tkk:"頂呱呱 APP",pizzahut:"必勝客官網或 APP",dominos:"達美樂官網或 APP",dandan:"丹丹漢堡門市與官方社群",sixstar:"六星炸雞門市與官方社群"};

function fillStores(){
  const t=$("type").value,cur=$("store").value;
  const list=Object.values(STORES).filter(s=>!t||s.type===t);
  $("store").innerHTML='<option value="">全部店家</option>'+list.map(s=>`<option value="${esc(s.id)}">${esc(s.name)}</option>`).join("");
  if(list.some(s=>s.id===cur))$("store").value=cur;
}
const saveF=()=>{try{localStorage.setItem(LS+".f",JSON.stringify({city:$("city").value,type:$("type").value,store:$("store").value}))}catch(e){}};
function visibleStores(){
  const t=$("type").value,s=$("store").value;
  return Object.values(STORES).filter(x=>(!s||x.id===s)&&(!t||x.type===t));
}
function allDeals(){
  const now=dayNum(today()),out=[];
  for(const [id,d] of Object.entries(data)){
    if(!STORES[id]||!Array.isArray(d?.deals))continue;
    for(const x of d.deals){
      const end=dayNum(x.end);
      if(end!=null&&end<now)continue;
      const pub=dayNum(x.published);
      if(end==null&&pub!=null&&now-pub>14*864e5)continue;
      out.push({...x,store:id,_end:end,_start:dayNum(x.start),_pub:pub});
    }
  }
  return out;
}
function render(){
  const city=$("city").value,q=$("q").value.trim().toLowerCase();
  const vis=new Set(visibleStores().map(s=>s.id));
  const now=dayNum(today());
  const base=allDeals().filter(d=>{
    const r=(Array.isArray(d.regions)&&d.regions.length?d.regions:["全台"]).map(normCity);
    if(city&&!r.some(x=>x==="全臺"||x.includes(city)||city.includes(x)))return false;
    if(q&&!(d.title+" "+(d.detail||"")+" "+(d.channel||"")+" "+STORES[d.store].name).toLowerCase().includes(q))return false;
    return true;
  });
  // same story reported by several outlets or listed under several stores: keep one card
  base.sort((a,b)=>(a._end??9e15-(a._pub??0))-(b._end??9e15-(b._pub??0)));
  const cards=[];
  for(const d of base){
    const g=grams(d.title);
    const hit=cards.find(c=>c.url===d.url||similar(c.g,g));
    if(hit){if(!hit.stores.includes(d.store))hit.stores.push(d.store)}
    else cards.push({...d,g,stores:[d.store]});
  }
  const t=$("type").value,sel=$("store").value;
  $("chips").innerHTML=Object.values(STORES).filter(s=>!t||s.type===t).map(s=>{const n=cards.filter(c=>c.stores.includes(s.id)).length;return `<button type="button" class="chip${sel===s.id?" on":""}" data-s="${esc(s.id)}">${esc(s.name)}<small>${n}</small></button>`}).join("");
  const rows=cards.filter(c=>c.stores.some(id=>vis.has(id)));
  $("count").innerHTML=`共 <b>${rows.length}</b> 則優惠`+(city?`・${esc(city)}`:"");
  $("updated").textContent=updatedAt?`資料更新於 ${ago(updatedAt)}（每 3 小時自動更新）`:"";
  if(!rows.length){
    $("list").innerHTML=`<div class="empty" style="grid-column:1/-1"><b>${loadError?"資料載入失敗":updatedAt?"目前沒有符合條件的優惠":"還沒有優惠資料"}</b>${loadError?"請重新整理頁面再試一次。":updatedAt?"換個縣市、類型或關鍵字看看。":"第一次自動更新完成後就會出現。"}</div>`;
    return;
  }
  $("list").innerHTML=rows.map(d=>{
    const badges=d.stores.map(id=>{const s=STORES[id];const color=/^#[0-9a-f]{3,8}$/i.test(s.color)?s.color:"#d93a26";return `<span class="brand" style="background:${color}">${esc(s.name)}</span>`}).join("");
    const left=d._end!=null?Math.round((d._end-now)/864e5):null;
    const notYet=d._start!=null&&d._start>now;
    const tags=[];
    if(notYet)tags.push(`<span class="tag">${esc(String(d.start).slice(5))} 開始</span>`);
    else if(left!=null&&left<=3)tags.push(`<span class="tag hot">${left===0?"今天結束":"剩 "+left+" 天"}</span>`);
    if(d.channel)tags.push(`<span class="tag">${esc(d.channel)}</span>`);
    const reg=(Array.isArray(d.regions)&&d.regions.length?d.regions:["全台"]).join("、");
    const url=/^https:\/\//.test(d.url||"")?d.url:"";
    const period=(d.start||d.end)?`${esc(d.start||"即日起")} ～ ${esc(d.end||"售完為止")}`:d.published?`新聞發布 ${esc(d.published)}`:"期間未公布";
    return `<article class="deal"><div class="top">${badges}${tags.join("")}</div>
      <h3>${esc(d.title)}</h3>${d.detail?`<p>${esc(d.detail)}</p>`:""}
      <div class="meta"><span>${period}</span><span>${esc(reg)}</span>${url?`<a href="${esc(url)}" target="_blank" rel="noopener">看新聞 ↗</a>`:""}</div></article>`;
  }).join("");
}

$("city").innerHTML='<option value="">全部縣市</option>'+CITIES.map(c=>`<option>${c}</option>`).join("");
$("type").addEventListener("change",()=>{fillStores();saveF();render()});
["city","store"].forEach(i=>$(i).addEventListener("change",()=>{saveF();render()}));
$("q").addEventListener("input",render);
$("chips").addEventListener("click",e=>{
  const b=e.target.closest(".chip");if(!b)return;
  $("store").value=$("store").value===b.dataset.s?"":b.dataset.s;saveF();render();
});
$("clear").addEventListener("click",()=>{$("city").value="";$("type").value="";fillStores();$("store").value="";$("q").value="";saveF();render()});

function renderCoupons(){
  const ids=Object.keys(cData).filter(id=>STORES[id]);
  const all=[];
  for(const id of ids)for(const c of cData[id].coupons||[])all.push({...c,store:id,_pub:dayNum(c.published)});
  all.sort((a,b)=>(b._pub??0)-(a._pub??0));
  const cards=[];
  for(const d of all){
    const g=grams(d.title);
    const hit=cards.find(c=>c.url===d.url||similar(c.g,g));
    if(hit){if(!hit.stores.includes(d.store))hit.stores.push(d.store);for(const x of d.codes||[])if(!hit.codes.includes(x))hit.codes.push(x)}
    else cards.push({...d,g,stores:[d.store],codes:[...(d.codes||[])]});
  }
  $("cChips").innerHTML=[`<button type="button" class="chip${cStore?"":" on"}" data-s="">全部<small>${cards.length}</small></button>`].concat(ids.map(id=>`<button type="button" class="chip${cStore===id?" on":""}" data-s="${esc(id)}">${esc(STORES[id].name)}<small>${cards.filter(c=>c.stores.includes(id)).length}</small></button>`)).join("");
  const show=(cStore?[cStore]:ids);
  $("ways").innerHTML=`<b>官方領券管道</b><ul>${show.filter(id=>WAYS[id]).map(id=>`<li>${esc(STORES[id].name)}：${WAYS[id]}</li>`).join("")}</ul>`;
  const rows=cards.filter(c=>!cStore||c.stores.includes(cStore));
  $("cCount").innerHTML=`共 <b>${rows.length}</b> 則優惠券消息`;
  $("cUpdated").textContent=cUpdated?`資料更新於 ${ago(cUpdated)}（每 3 小時自動更新）`:"";
  if(!rows.length){$("cList").innerHTML=`<div class="empty" style="grid-column:1/-1"><b>${cUpdated?"最近 14 天沒有找到優惠券新聞":"還沒有優惠券資料"}</b>${cUpdated?"可以先從上面的官方管道領券。":"下一次自動更新完成後就會出現。"}</div>`;return}
  $("cList").innerHTML=rows.map(d=>{
    const badges=d.stores.map(id=>{const s=STORES[id];const color=/^#[0-9a-f]{3,8}$/i.test(s.color)?s.color:"#d93a26";return `<span class="brand" style="background:${color}">${esc(s.name)}</span>`}).join("");
    const url=/^https:\/\//.test(d.url||"")?d.url:"";
    const codes=d.codes.map(c=>`<div class="code"><span>優惠碼</span><b>${esc(c)}</b><button type="button" class="ghost" data-copy="${esc(c)}">複製</button></div>`).join("");
    return `<article class="deal"><div class="top">${badges}${d.channel?`<span class="tag">${esc(d.channel)}</span>`:""}</div>
      <h3>${esc(d.title)}</h3>${codes}
      <div class="meta"><span>新聞發布 ${esc(d.published||"")}</span>${url?`<a href="${esc(url)}" target="_blank" rel="noopener">看新聞 ↗</a>`:""}</div></article>`;
  }).join("");
}
$("cChips").addEventListener("click",e=>{const b=e.target.closest(".chip");if(!b)return;cStore=b.dataset.s;renderCoupons()});
$("cList").addEventListener("click",async e=>{
  const b=e.target.closest("[data-copy]");if(!b)return;
  try{await navigator.clipboard.writeText(b.dataset.copy);b.textContent="已複製"}catch(err){b.textContent="請手動複製"}
  setTimeout(()=>{b.textContent="複製"},1500);
});
function route(){
  const c=location.hash==="#coupons";
  $("dealsView").hidden=c;$("couponView").hidden=!c;
  $("tabDeals").toggleAttribute("aria-current",!c);$("tabCoupons").toggleAttribute("aria-current",c);
  if(c){$("tabCoupons").setAttribute("aria-current","page")}else{$("tabDeals").setAttribute("aria-current","page")}
}
addEventListener("hashchange",route);route();

(async()=>{
  try{
    const bust="?t="+Date.now();
    const [types,deals]=await Promise.all([
      fetch("stores.json"+bust).then(r=>{if(!r.ok)throw 0;return r.json()}),
      fetch("deals.json"+bust).then(r=>r.ok?r.json():{}).catch(()=>({}))
    ]);
    const cp=await fetch("coupons.json"+bust).then(r=>r.ok?r.json():{}).catch(()=>({}));
    cData=cp.stores||{};cUpdated=cp.updatedAt||null;
    TYPES=types;STORES={};
    TYPES.forEach(t=>t.stores.forEach(s=>STORES[s.id]={...s,type:t.id}));
    data=deals.stores||{};updatedAt=deals.updatedAt||null;
  }catch(e){loadError=true}
  $("type").innerHTML='<option value="">全部類型</option>'+TYPES.map(t=>`<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("");
  try{const f=JSON.parse(localStorage.getItem(LS+".f")||"{}");if(f.city)$("city").value=f.city;if(f.type)$("type").value=f.type;fillStores();if(f.store)$("store").value=f.store}catch(e){fillStores()}
  render();renderCoupons();
})();
}
