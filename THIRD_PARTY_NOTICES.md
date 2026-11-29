# 第三方授權與資料使用

MateriaRadar 自有程式碼與自有文件採根目錄的 [MIT License](LICENSE)。
第三方程式、圖資、引用資料與商標的原有權利不因本專案開源而改變。

## 程式與安裝器

Python、Tk、Matplotlib、NumPy、Pillow、certifi、OpenPyXL、OpenCC 及其他
鎖定套件保留各自授權。發行包內的套件授權檔及套件清單列出實際版本。
Inno Setup 語言檔沿用原作者及 [Inno Setup 授權](packaging/windows/vendor/INNO-LICENSE.txt)。
安裝器不會授權使用者使用第三方商標背書。

## 地圖及供應商名錄

- OpenStreetMap：© OpenStreetMap contributors，資料採 ODbL；
  [著作權與授權](https://www.openstreetmap.org/copyright)。
  線上圖塊另遵守[服務使用規則](https://operations.osmfoundation.org/policies/tiles/)。
- OpenSeaMap：海圖疊圖保留 OpenSeaMap 與 OpenStreetMap attribution；
  [專案說明](https://www.openseamap.org/)。
- Natural Earth：世界底圖資料為公眾領域；
  [使用條款](https://www.naturalearthdata.com/about/terms-of-use/)。
- GeoNames：選用地名及近似定位依 CC BY 4.0 標示來源；
  [資料與授權](https://www.geonames.org/export/)。
- Global Energy Monitor Global Chemicals Inventory（2025 年 11 月）、
  Oxford SFI Global Ethylene Production Database（Kampmann 等，2025）：
  選用紀錄依 CC BY 4.0，個別資料來源及變更說明保存在
  `src/feedstock/assets/suppliers.json` 的 `credits` 及廠區紀錄。
  [GEM](https://globalenergymonitor.org/projects/global-chemicals-inventory/)、
  [Oxford 資料集](https://doi.org/10.5281/zenodo.17866398)、
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- 美國 EPA、EIA 及其他政府或公司公開資料：以個別紀錄連結、年度及查核說明為準。
  供應商的業務聯絡資訊不是授權發送行銷訊息的名單。

廠址、地名概位、區域及國家位置是不同精度，不代表已確認的即時工廠營運狀態。

## 價格、資料庫及 Excel

MIT 授權適用於程式，不把上游價格、評估值、資料庫或圖資重新授權為 MIT。
隨附歷史資料及 Excel 是有日期的資料快照；各筆資料保留來源和報價口徑，
並非即時價格、交易建議或對第三方再散布權的保證。使用或再散布資料前，
請按該來源的授權與使用條件確認可用範圍。需要帳號、付費或另行授權的
資料不可因程式開源而繞過原限制。

私人金鑰、使用者偏好、爬蟲原始回應、正式執行日誌及內部工作簿不隨原始碼發布。
