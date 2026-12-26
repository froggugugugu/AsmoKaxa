# AsmoKaxa（アスモカシャ）

家族の予定を映す卓上の箱。Raspberry Pi 3 Model B 以降 + 公式7インチタッチディスプレイ用。

名前はバスク語の asmo（予定・つもり）+ kaxa（箱）。予定を登録するアプリ **AsmoGu** と対になる、見るだけのビューワー。

Googleカレンダー3人分を、800×480の画面いっぱいに月表示する。

- 紹介ページ: <https://froggugugugu.github.io/AsmoKaxa/>（[docs/index.html](docs/index.html)）
- ケース（3Dプリント用のSTL）: [case/README.md](case/README.md)
- ライセンス: [MIT](LICENSE)

- 1日のマスを3行に分け、1行＝1人。行の位置と色で誰の予定かわかる
- 「前月」「今月」「次月」ボタン（左右スワイプも可）で月を切り替え
- 日本の祝日（振替休日を含む）を赤字＋名前で表示。ネット不要で計算する（設定でオフにできる）
- ↻ をタップすると、10分おきの自動更新を待たずに今すぐ予定を取り直す
- 日付をタップするとその日の詳細（時刻・場所）
- ⚙ をタップすると設定用QRを表示 → スマホで読み取って設定
- 電源を切る / 再起動は、⚙ の画面かスマホの設定ページから（電源ケーブルを抜く前に「電源を切る」）
- 3分さわらないと今月に戻る。日付が変わると自動で表示が切り替わる
- 月のアイコンをタップすると画面を消す。30分さわらないときも自動で消える（時間は設定で変更・オフ可）。画面にさわると戻る

## 対象の機種

Raspberry Pi 3 Model B 以降（3B / 3B+ / 3A+ / 4B / 5 など）。メモリ1GBの3Bで動くように作ってある。

- 画面: 公式7インチタッチディスプレイ（800×480）
- microSDカード: 32GB以上
- 電源: 3B / 3B+ は 5V 2.5A（micro USB）。弱い電源だと不安定になる
- Wi-Fi: 3B は 2.4GHz のみ対応（5GHz のSSIDにはつながらない）。3B+ 以降は 5GHz も可
- 3A+ はメモリが512MBなので、動くが表示の切り替えが遅くなることがある

## ラズパイへの入れ方

### 1. Raspberry Pi Imager で microSD にOSを書き込む

2026年12月時点の Raspberry Pi Imager（2.x）の手順。画面の文言はバージョンで少し変わることがある。

1. PC / Mac に [Raspberry Pi Imager](https://www.raspberrypi.com/software/) を入れて起動し、microSD をカードリーダーに挿す
2. **Device**: 使う機種を選ぶ（例: Raspberry Pi 3）→ Next
3. **OS**: いちばん上に出る **Raspberry Pi OS (64-bit)** を選ぶ → Next
   - デスクトップ付きの標準版を選ぶ。**Lite は画面が出ないので不可**、Full は余計なアプリが多いので不要
   - 現行は Debian 13（Trixie）ベース
4. **Storage**: 挿した microSD を選ぶ → Next（中身は全部消える）
5. **Customisation**: 順に入力して Next
   - Hostname: ラズパイの名前（例: `asmokaxa`）
   - Localisation: タイムゾーン `Asia/Tokyo`、キーボード `jp`
   - Username and password: ログイン用のユーザー名とパスワード
   - Wi-Fi: 家のWi-FiのSSIDとパスワード（設定に使うスマホと同じネットワーク）
   - Remote access: **SSH を有効**にする（下の手順2でファイルを送るのに使う）
6. **Writing**: 内容を確認して Write →「I understand, erase and write」で書き込み開始
7. 書き込みと検証が終わったら Finish。microSD を抜く

### 2. ラズパイを起動してアプリを入れる

1. ディスプレイをつないだラズパイに microSD を挿して電源を入れる
   （初回起動は数分かかる。デスクトップが出るまで待つ）
2. このフォルダをラズパイにコピーする。Macからなら（`ユーザー名` と `asmokaxa` は手順1で決めたもの）:

   ```bash
   rsync -av --exclude .venv --exclude venv --exclude .git ./ ユーザー名@asmokaxa.local:asmokaxa/
   ```

3. ラズパイに入ってインストールする:

   ```bash
   ssh ユーザー名@asmokaxa.local
   ```

   ```bash
   bash asmokaxa/install.sh
   ```

   ```bash
   sudo reboot
   ```

再起動するとカレンダーが全画面で出る。初回は設定用QRが自動表示される。

`asmokaxa.local` でつながらないときは、ルーターの管理画面などでラズパイのIPアドレスを調べて代わりに使う。
キーボードとマウスをラズパイにつないで、USBメモリでフォルダを渡して端末から `bash install.sh` でもよい。

## Macで動かして確認する

```bash
bash run-local.sh
```

初回だけライブラリを `.venv/` に入れる。起動したらブラウザで `http://localhost:8080/` を開く
（7インチと同じ見え方にするには、ウィンドウを 800×480 にする）。止めるときは Ctrl+C。

## 設定（スマホ）

1. 画面のQRを、ラズパイと同じWi-Fiにつないだスマホで読み取る
2. 3人分の名前・色・GoogleカレンダーのURLを入れて「保存する」

GoogleカレンダーのURLは、PCのGoogleカレンダー → 設定 → 対象カレンダー →
「カレンダーの統合」→ **「iCal形式の非公開URL」**。1人に複数ある場合は改行して並べる。

### スマホだけでURLを取る方法

「Googleカレンダー」アプリにはこのURLを表示する項目がないので、スマホのブラウザでPC版を開いて取る。

1. Safari か Chrome で `calendar.google.com` を開いてログイン
   （アプリが開いてしまう場合は、アドレスを長押し →「新しいタブで開く」）
2. PC版表示に切り替える
   - iPhone（Safari）: アドレスバーの「ぁあ」→「デスクトップ用Webサイトを表示」
   - Android（Chrome）: 右上の「︙」→「PC版サイト」にチェック
3. 右上の歯車 →「設定」（画面が細かいので拡大しながら操作）
4. 左の「マイカレンダーの設定」から表示したいカレンダーをタップ
5. 下のほうの「カレンダーの統合」→ **「iCal形式の非公開URL」** をコピー
   （伏せ字のときは目のアイコンで表示）
6. QRで開いた設定ページの、その人のURL欄に貼り付けて保存

注意:

- 「公開URL」ではなく「非公開URL」のほう
- 3人それぞれのGoogleアカウントでログインして取る
- このURLを知っている人は予定を全部読める。漏れたら同じ画面の「リセット」で無効にできる
- 職場や学校のアカウントは、管理者の設定で「非公開URL」が出ないことがある
- メニューの名前はGoogle側の変更で少し違っていることがある

## メモ

- 予定は既定で10分おきに取得。ネットが切れても最後に取得した内容を表示し続ける
- 設定は `data/config.json` に保存（非公開URLを含むので他人に渡さない）
- 設定画面にパスワードはない。家のWi-Fi内の人なら誰でも開ける前提
- サーバーの様子: `systemctl status asmokaxa` / ポートは 8080
- 画面オフはバックライトを消している（`/sys/class/backlight/*/bl_power`）。消えずに黒い画面になるだけのときは `install.sh` をもう一度実行する
- 設定と関係なく画面が消える場合: `sudo raspi-config` → Display Options → Screen Blanking をオフ
