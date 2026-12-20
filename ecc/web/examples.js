const $=sel=>document.querySelector(sel);
const all=sel=>Array.from(document.querySelectorAll(sel));
function select(group,index){
  group.forEach((el,i)=>el.setAttribute('aria-pressed',i===index));
}
const api='https://arthaa.xyz/api/v1/companies/INFY/fundamentals';
const samples=[
  'curl "'+api+'" '+String.fromCharCode(92)+'\n  -H "Authorization: Bearer $ARTHA_API_KEY"',
  `import os, requests

url = "${api}"
key = os.environ["ARTHA_API_KEY"]
headers = {"Authorization": f"Bearer {key}"}
r = requests.get(url, headers=headers, timeout=20)
r.raise_for_status()
print(r.json())`,
  `const url = "${api}";
const key = process.env.ARTHA_API_KEY;
const headers = { Authorization: "Bearer " + key };

const res = await fetch(url, { headers });
if (!res.ok) throw Error(res.statusText);
console.log(await res.json());`
];
const languages=all('.code-tabs>div button');
let feedback;
function language(i){
  select(languages,i);
  $('#copy span').textContent='Copy';
  const snippet=$('#request');
  snippet.replaceChildren();
  for(const part of samples[i].split(/(INFY|ARTHA_API_KEY|curl|Authorization|Bearer)/g)){
    if(/^(INFY|ARTHA_API_KEY|curl|Authorization|Bearer)$/.test(part)){
      const mark=document.createElement('mark');mark.textContent=part;snippet.append(mark);
    }else snippet.append(part);
  }
}
languages.forEach((b,i)=>b.onclick=()=>language(i));
language(0);
$('#copy').onclick=async()=>{
  const result=$('#copy span');
  try{
    await navigator.clipboard.writeText($('#request').textContent);
    result.textContent='Copied';
  }catch{
    const range=document.createRange();
    range.selectNodeContents($('#request'));
    getSelection().removeAllRanges();
    getSelection().addRange(range);
    result.textContent='Press Ctrl+C';
  }
  clearTimeout(feedback);
  feedback=setTimeout(()=>result.textContent='Copy',2500);
};
$('#stream').innerHTML=Array.from({length:26},(_,i)=>
  `<path stroke-width=".85" stroke-dasharray="${40+i*4} ${160-i*4}" style="animation-delay:${-i*.31}s" d="M-10 ${24+i*4} C400 ${190-i*6} 775 ${-80+i*11} 1410 ${40+i*3}"/>`).join('');
