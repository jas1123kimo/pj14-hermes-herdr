# PJ14｜用 Herdr 分窗執行兩個 Hermes 任務

延續 PJ13 的虛構 SIM-B 計時器。PJ13 用一個模型提案、失敗後重試。PJ14 用兩個不同問題交叉檢查，意見不合就停下，交給人判讀。

## 先跑離線版

在解壓後的專案目錄使用 Linux、Python 3.10+ 和 g++（C++17）。只用 Python 標準函式庫。

~~~sh
python3 main.py
python3 main.py --mode conflict
python3 -m unittest -v
~~~

第一行使用預設答案，實際編譯 C++，預期 READY_FOR_REVIEW。第二行故意讓兩邊不一致，預期 HOLD，退出碼 1。第三行執行五項測試。未裝編譯器時可以先讀 examples 下的兩份 report.json。

## 在 Herdr 看兩個 Hermes 工作

先安裝並設定 [Hermes Agent](https://github.com/NousResearch/hermes-agent) 和 [Herdr](https://herdr.dev/tui/docs/cli-reference/)。先以虛構規格測試。live 使用 Hermes 已設定的模型，可能呼叫雲端且產生費用。若要全地端，先確認模型及相關服務都指向內網。提示詞要求不用工具，無法強制隔離權限。

1. 在一般終端確認模型能回答。執行 `hermes -z "Reply with OK"`。
2. 啟動 `herdr`，在其中一個本機 Bash 或 Zsh 分窗切換至專案目錄。
3. 執行 `python3 main.py --herdr`。這一步測試真分窗搭配模擬回答。原視窗等結果，右側顯示 ticks，下方顯示 us。
4. 執行 `python3 main.py --mode live --herdr`。這次每個新分窗會各自呼叫一次 hermes -z。分窗保留供查看，每次重跑會新增兩個。只想測 Hermes 時可省略 --herdr。
5. 看原視窗印出的 runs 子目錄。ticks.json 和 us.json 保存問題與回覆。report.json 記錄比對結果。只有通過才輸出 candidate.h，供人工審查。

選用的 [Herdr 狀態外掛](https://github.com/motionharvest/herdr/blob/main/website/src/content/docs/integrations.mdx) 可透過 `herdr integration install hermes` 安裝。這會修改 Hermes 設定，需先有設定目錄並重新啟動 Hermes。PJ14 用結果檔交接，不依賴外掛。

## 對照程式看分工

- dispatch() 由 Python 分配工作。Herdr 的 pane split 建立終端，pane run 在新終端啟動 worker。無分窗模式則用兩個執行緒。
- worker() 讓 Hermes A 從規格算出 63、201 格。Hermes B 只換算微秒，得到 1250、4010。兩次呼叫可以共用同一個模型，仍可能犯相同錯誤。
- check() 用 (微秒 + 19) // 20 無條件進位。若 A 提出 62、200 就停止。若一致就編譯 timer.cpp，用工程師事先核對的目標時間驗收。
- test_both_wrong 讓 A 回 1 格、B 回 1 微秒。兩者換算一致，但實際 20 微秒遠低於需求，C++ 判定失敗。這說明為什麼同意票無法取代測試。

## 限制與排查

這是主機端教學範例，無硬體操作。固定每格 20 微秒，僅適用內附規格。換規格時需同步核對 Python 的換算與 C++ 驗收基準。這種簡單算術可直接寫公式，雙角色設計用於練習分工與驗證。

若 HOLD，先查 report.json 的 error 或 diagnostic。Hermes 需回傳純 JSON，含 program、erase 兩個 1 到 65535 的整數。分窗模式需支援 pane split --current 和 pane run。分窗結果逾時 150 秒即停止等待，請自行檢查殘留程序。自動測試使用替身命令驗證參數和結果檔，未連上實際 Hermes 或 Herdr。
