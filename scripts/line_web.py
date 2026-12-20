"""Presentation for the shared Phase 1 MJPEG/status server."""

LINE_PAGE = """<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PBL6 · Kiểm thử nhận diện line</title>
<style>
body { margin: 2rem auto; padding: 0 1rem; max-width: 960px; font: 1rem system-ui;
       background: #151719; color: #f5f5f5; }
h1 { font-size: 1.5rem; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: .35rem 1rem; }
dd { margin: 0; font-variant-numeric: tabular-nums; }
img { display: block; width: 100%; height: auto; }
.capture-controls { display: flex; align-items: center; gap: .55rem; flex-wrap: wrap; margin: 1rem 0 .35rem; }
select, button { padding: .55rem .7rem; font: inherit; border: 1px solid #737b84; border-radius: .35rem; }
select { background: #22272d; color: #f5f5f5; }
button { background: #a8e6c1; color: #10241b; font-weight: 650; }
button:disabled { background: #343b40; color: #d5d9dc; }
#capture-status { min-height: 1.4em; margin: .2rem 0 1rem; color: #cbd3d8; }
</style>
<h1>Kiểm thử nhận diện line</h1>
<p id="connection" role="status">Đang kết nối…</p>
<div class="capture-controls">
  <label for="scene">Cảnh thử</label>
  <select id="scene">
    <option value="luoi-hieu-chuan">Lưới hiệu chuẩn</option>
    <option value="tam-va-huong-tien">Dấu tâm và hướng tiến</option>
    <option value="line-thang-tam">Line thẳng giữa</option>
    <option value="line-thang-trai">Line thẳng lệch trái</option>
    <option value="line-thang-phai">Line thẳng lệch phải</option>
    <option value="cua-trai">Cua trái</option>
    <option value="cua-phai">Cua phải</option>
    <option value="cua-phan-sang">Cua có phản sáng</option>
    <option value="bong-do">Bóng đổ</option>
    <option value="line-dut-do-loe">Line chia đoạn do lóe</option>
    <option value="marker-don">Marker đơn</option>
    <option value="marker-kep">Marker kép</option>
    <option value="marker-ba">Marker ba vạch</option>
    <option value="line-sat-bien">Line chỉ thấy một mép</option>
    <option value="mat-line">Mất line hoàn toàn</option>
  </select>
  <button id="capture" type="button" disabled>Chụp PNG</button>
</div>
<p id="capture-status" role="status"></p>
<dl id="metrics"></dl>
<img id="pictures" src="/stream.mjpg" alt="Ảnh gốc, ảnh xám, overlay và hai mặt nạ nhị phân">
<script>
const connection = document.querySelector('#connection');
const metrics = document.querySelector('#metrics');
const pictures = document.querySelector('#pictures');
const capture = document.querySelector('#capture');
const captureStatus = document.querySelector('#capture-status');
const scene = document.querySelector('#scene');
let snapshotAvailable = false;
let takingSnapshot = false;
function updateCaptureButton() { capture.disabled = !snapshotAvailable || takingSnapshot; }
capture.addEventListener('click', async () => {
  takingSnapshot = true;
  updateCaptureButton();
  captureStatus.textContent = 'Đang tải PNG…';
  const selectedScene = scene.value;
  try {
    const response = await fetch('/snapshot.png', {cache: 'no-store', signal: AbortSignal.timeout(5000)});
    if (response.status === 503) throw Error('Chưa có ảnh mới. Hãy đợi luồng hình rồi thử lại.');
    if (response.status === 429) throw Error('Đang có lượt chụp khác. Hãy thử lại.');
    if (!response.ok) throw Error('Tải PNG thất bại. Hãy thử lại.');
    const png = await response.blob();
    const url = URL.createObjectURL(png);
    const download = document.createElement('a');
    const time = new Date().toISOString().replace(/[-:.]/g, '');
    const frameId = response.headers.get('X-Frame-Id') ?? 'frame';
    download.href = url;
    download.download = selectedScene + '-' + time + '-' + frameId + '.png';
    document.body.appendChild(download);
    download.click();
    download.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
    captureStatus.textContent = 'Đã gửi ' + download.download + ' tới thư mục tải xuống.';
  } catch (error) {
    captureStatus.textContent = error.name === 'TimeoutError'
      ? 'Hết thời gian chờ tải PNG.' : error.message;
  } finally {
    takingSnapshot = false;
    updateCaptureButton();
  }
});
function number(value) { return value == null ? '—' : value.toFixed(2); }
async function refresh() {
  try {
    const response = await fetch('/status.json', {
      cache: 'no-store', signal: AbortSignal.timeout(2000)
    });
    if (!response.ok) throw Error();
    const s = await response.json();
    const v = s.vision;
    snapshotAvailable = s.snapshot_available === true;
    updateCaptureButton();
    connection.textContent = s.state + ' · ' + s.model + ' · ' + s.width + '×' + s.height;
    pictures.style.visibility = s.state === 'stalled' || s.state === 'camera_fault' ||
      s.frame_available === false ? 'hidden' : 'visible';
    const rows = [['Phân ngưỡng', s.threshold_mode], ['Focus (D)', number(s.lens_dioptres)],
                  ['FPS xử lý', number(s.fps)]];
    if (v) rows.push(['Trạng thái', v.tracking_state], ['Offset thô (px)', number(v.offset_px)],
                     ['Offset EMA (px)', number(v.filtered_offset_px)], ['Confidence', number(v.confidence)],
                     ['Hàng hợp lệ', v.valid_scanlines + '/' + v.total_scanlines],
                     ['Nguồn tâm', v.center_source ?? '—'],
                     ['Hàng nội suy', v.interpolation_source_rows?.join(', ') || '—'],
                     ['Hàng gần nhất', v.nearest_valid_row ?? '—'],
                     ['Hàng normal / wide / ambiguous', [v.normal_scanline_count, v.wide_region_count, v.ambiguous_count].join(' / ')],
                     ['Xử lý OpenCV (ms)', number(v.processing_ms)]);
    metrics.replaceChildren(...rows.flatMap(([label, value]) => {
      const term = document.createElement('dt');
      const detail = document.createElement('dd');
      term.textContent = label;
      detail.textContent = value;
      return [term, detail];
    }));
  } catch {
    snapshotAvailable = false;
    updateCaptureButton();
    connection.textContent = 'Mất kết nối với công cụ line';
    pictures.style.visibility = 'hidden';
  }
  setTimeout(refresh, 750);
}
refresh();
</script>
</html>""".encode()
