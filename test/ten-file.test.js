import test from 'node:test';
import assert from 'node:assert/strict';
import { docTenFile, linkSP, taoCaption, taoHashtag } from '../chung/ten-file.js';

const P = '1738851452023047589_1412_';
const MAU = {
  'ao_khoac_bomber_nam_phong_cach_han_quoc_10s': 'Áo khoác bomber nam phong cách Hàn Quốc',
  'ao_khoac_gio_nam_tron_savani_2_lop_mu_th_10s': 'Áo khoác gió nam trơn Savani 2 lớp',
  'ao_so_mi_ke_soc_xanh__nau_vai_linen_cao_10s': 'Áo sơ mi kẻ sọc xanh nâu vải linen',
  'ao_so_mi_nam_tay_dai_fatx_phom_rong_boxy_10s': 'Áo sơ mi nam tay dài Fatx phom rộng boxy',
  'ao_thun_nam_oversize_cotton_cao_cap_in_m_10s': 'Áo thun nam oversize cotton cao cấp',
  'ao_phong_be_trai_vai_cotton_in_hinh_cuc_catghep_10s': 'Áo phông bé trai vải cotton in hình',
  'bo_be_trai_ao_polo_sat_nach_phoi_mau_qua_catghep_10s': 'Bộ bé trai áo polo sát nách phối màu',
  'bo_be_trai_gan_to_ong_ao_sat_nach_quan_s_catghep_10s': 'Bộ bé trai gân tổ ong áo sát nách',
  'bo_do_be_trai_hoa_tiet_cun_phoi_cung_qua_10s': 'Bộ đồ bé trai họa tiết cún',
  'combo_3_bo_quan_ao_be_trai_mua_he_size_d_10s (1)': 'Combo 3 bộ quần áo bé trai mùa hè',
  'deal_mo_ban___bo_cach_tan_gam_hoa_van_nh_10s': 'Deal mở bán bộ cách tân gấm hoa văn',
  'quan_jean_ong_suong_nam_lados__4203_chat_10s': 'Quần jean ống suông nam Lados 4203',
  'quan_jogger_nam_day_dan_chat_vai_umi_han_10s': 'Quần jogger nam dày dặn chất vải umi Hàn',
  'quan_jogger_nam_denim_cotton_co_gian_da_10s': 'Quần jogger nam denim cotton co giãn',
  'quan_jogger_nam_lexronan_dept__in_chuyen_10s (1)': 'Quần jogger nam Lexronan Dept',
  'quan_kaki_tui_hop_nam_baggy_10s': 'Quần kaki túi hộp nam baggy',
  'quan_short_kaki_nam_tui_hop_thoi_trang_10s': 'Quần short kaki nam túi hộp thời trang',
  'quan_short_tui_hop_nam_10s': 'Quần short túi hộp nam',
  'quan_sot_jean_nam_ong_suong_co_gian__mk_10s': 'Quần sọt jean nam ống suông co giãn',
  'quan_tui_hop_jogger_nam_lung_thun__chat_10s': 'Quần túi hộp jogger nam lưng thun',
};
for (const [ma, ten] of Object.entries(MAU)) test(`thêm dấu: ${ten}`, () => assert.equal(docTenFile(`${P}${ma}.mp4`).ten, ten));

test('mã sản phẩm và link', () => {
  const t = docTenFile(`${P}quan_short_tui_hop_nam_10s.mp4`);
  assert.equal(t.maSP, '1738851452023047589');
  assert.equal(linkSP(t.maSP), 'https://shop.tiktok.com/view/product/1738851452023047589?region=VN&locale=vi');
  assert.equal(docTenFile('quay thử.mp4').maSP, null);
  assert.equal(docTenFile('quay thử.mp4').ten, 'quay thử');
  assert.equal(linkSP(null), null);
  assert.equal(docTenFile('12345.mp4').maSP, null);
});

test('caption và hashtag', () => {
  const cd = { hashtag: '#thoitrangnam', hashtagBe: '#thoitrangtreem' };
  assert.equal(taoCaption('{tên sản phẩm}, xem ở giỏ hàng nhé!', 'Áo $& A'), 'Áo $& A, xem ở giỏ hàng nhé!');
  assert.equal(taoHashtag('ao_so_mi_ke_soc', cd), '#aosomi #thoitrangnam');
  assert.equal(taoHashtag('bo_do_be_trai_hoa_tiet', cd), '#bodo #thoitrangtreem');
  assert.equal(taoHashtag('phu_kien', cd), '#thoitrangnam');
});
