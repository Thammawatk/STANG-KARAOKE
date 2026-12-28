let player=null,ready=false,lastVideo=null,isPlaying=false,state=null;
const $=id=>document.getElementById(id);
function api(path,body){return fetch(path,{method:body?"POST":"GET",headers:body?{"Content-Type":"application/json"}:{},body:body?JSON.stringify(body):undefined}).then(async r=>{let d=await r.json();if(!r.ok)throw Error(d.error||"Request failed");return d})}

window.onYouTubeIframeAPIReady = () => {
    player = new YT.Player("player", {
        height: "100%",
        width: "100%",
        videoId: "",
        playerVars: {
            autoplay: 1,
            controls: 1,
            rel: 0,
            playsinline: 1
        },
        events: {
            onReady: () => {
                ready = true;

                if (state && state.current) {
                    lastVideo = state.current.video_id;
                    player.loadVideoById(state.current.video_id);
                }
            },
            onStateChange: e => {
                if (e.data === YT.PlayerState.ENDED) {
                    nextSong();
                }
            },
            onError: e => {
                console.error("YouTube Player Error:", e.data);
            }
        }
    });
};
function render(s){state=s;$("room-title").textContent=s.title;$("pin").textContent=s.guest_pin;$("qr").src="/api/rooms/"+encodeURIComponent(ROOM_ID)+"/qr";const url=location.origin+"/r/"+ROOM_ID;$("share-url").textContent=url;$("count").textContent=s.queue.length;
 const cur=s.current;if(cur){$("now-title").textContent=cur.title;$("now-requester").textContent="ขอเพลงโดย "+cur.requester;$("empty-player").classList.add("hidden");if(ready&&cur.video_id!==lastVideo){lastVideo=cur.video_id;player.loadVideoById(cur.video_id)}}else{$("now-title").textContent="ยินดีต้อนรับสู่ปาร์ตี้! 🎉";$("now-requester").textContent="สแกน QR แล้วส่งเพลงที่คุณชอบเข้ามาได้เลย";$("empty-player").classList.remove("hidden");lastVideo=null;if(ready)player.stopVideo()}
 const q=$("queue");q.innerHTML="";if(!s.queue.length){q.innerHTML='<div class="queue-empty">ยังไม่มีเพลงในคิว<br>ชวนเพื่อนสแกน QR ได้เลย</div>'}
 s.queue.forEach((song,i)=>{let el=document.createElement("div");el.className="queue-item";el.innerHTML='<span class="queue-num">'+String(i+1).padStart(2,"0")+'</span><div class="queue-info"><b></b><small></small></div><button class="remove-song" title="ลบเพลง">×</button>';el.querySelector("b").textContent=song.title;el.querySelector("small").textContent="ขอโดย "+song.requester;el.querySelector("button").onclick=()=>api("/api/rooms/"+ROOM_ID+"/control",{action:"remove",song_id:song.id}).catch(alert);q.appendChild(el)})}
async function nextSong(){if(!state||!state.queue.length){return}await api("/api/rooms/"+ROOM_ID+"/control",{action:"next"})}
$("next").onclick=nextSong;$("toggle").onclick=()=>{if(!ready)return;const st=player.getPlayerState();if(st===1)player.pauseVideo();else player.playVideo()};$("prev").onclick=()=>{if(ready&&state?.current)player.seekTo(0,true)};
$("clear").onclick=()=>{if(confirm("ต้องการล้างคิวทั้งหมดหรือไม่?"))api("/api/rooms/"+ROOM_ID+"/control",{action:"clear"})};
$("copy").onclick=()=>navigator.clipboard.writeText(location.origin+"/r/"+ROOM_ID).then(()=>$("copy").textContent="คัดลอกแล้ว ✓");
async function start(){try{state=await api("/api/rooms/"+ROOM_ID);render(state);const es=new EventSource("/api/rooms/"+ROOM_ID+"/events");es.onmessage=e=>render(JSON.parse(e.data));}catch(e){$("login-modal").classList.remove("hidden")}}
$("host-login").onclick=async()=>{try{await api("/api/rooms/"+ROOM_ID+"/host-login",{password:$("host-password").value});$("login-modal").classList.add("hidden");start()}catch(e){$("login-error").textContent=e.message}}
start();
