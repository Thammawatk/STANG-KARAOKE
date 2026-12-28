document.getElementById("create").addEventListener("click",async()=>{
 const err=document.getElementById("error");err.textContent="";
 const title=document.getElementById("title").value.trim(),password=document.getElementById("password").value;
 if(password.length<4){err.textContent="รหัสผ่านต้องมีอย่างน้อย 4 ตัวอักษร";return}
 const b=document.getElementById("create");b.disabled=true;b.textContent="กำลังสร้างห้อง…";
 try{const r=await fetch("/api/rooms",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({title,password})});const d=await r.json();if(!r.ok)throw Error(d.error||"สร้างห้องไม่สำเร็จ");location.href="/host/"+encodeURIComponent(d.room_id)}
 catch(e){err.textContent=e.message;b.disabled=false;b.innerHTML='สร้างห้องและเปิดจอหลัก <span>→</span>'}
});
