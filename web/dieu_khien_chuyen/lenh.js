// Chỉ gửi ý định; không gọi motor hay đổi servo trực tiếp.
const box=document.createElement('section');box.innerHTML='<h2>Nhiệm vụ xe</h2><label>Trạm (phân cách dấu phẩy) <input id="stations" value="tram_01,tram_02,tram_03,tram_04,tram_05,tram_06"></label><div id="tripbuttons"></div><p>Xe thật: xác nhận START trước khi chạy; chỉ chạy đủ tuyến cấu hình. Chưa hỗ trợ nhảy trạm hoặc Hủy và về.</p>';
document.body.insertBefore(box,document.querySelector('section'));
for(const [type,label] of [['BAT_DAU_CHUYEN','Bắt đầu chuyến'],['TAM_DUNG','Tạm dừng'],['TIEP_TUC','Tiếp tục'],['HUY_VA_VE','Hủy và về'],['DI_DEN_TRAM','Đến trạm đầu trong ô']]){
 const b=document.createElement('button');b.textContent=label;b.onclick=async()=>{try{const stations=document.getElementById('stations').value.split(',').map(x=>x.trim()).filter(Boolean);await api('/api/lenh',{loai:type,tram:type==='DI_DEN_TRAM'?stations[0]:stations});await refresh()}catch(e){alert(e.message)}};document.getElementById('tripbuttons').append(b);
}
