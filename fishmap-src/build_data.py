# 釣果マップのデータを作るスクリプト。
# 新しい釣果は RECORDS に1行ずつ足して、このスクリプトを実行すると catches.json が更新される。
# 1行 = "日付|魚の名前|サイズ|エリアキー|スポットキー(空可)|情報源|URL|メモ"
# ダイビング・シュノーケルの目撃情報は SIGHTINGS に書く（形式はそちらのコメント参照）
import json, os, hashlib
from taxa import CATS, taxa_for

AREAS = {
 # key: (表示名, 中心lat, 中心lng, 円の半径km, グループ)
 "ISG_C": ("石垣島 市街・港まわり（八島・サザンゲート・新川）", 24.338, 124.155, 3.0, "八重山"),
 "ISG_W": ("石垣島 西部（名蔵・川平・崎枝・富崎）", 24.420, 124.130, 6.0, "八重山"),
 "ISG_N": ("石垣島 北部（伊原間〜平久保・野底・久宇良）", 24.545, 124.280, 7.5, "八重山"),
 "ISG_E": ("石垣島 東南部（真栄里・白保・宮良・伊野田）", 24.390, 124.240, 7.0, "八重山"),
 "ISG":   ("石垣島（場所の記載なし・船釣り含む）", 24.440, 124.200, 14.0, "八重山"),
 "IRI":   ("西表島・西表島近海", 24.330, 123.820, 16.0, "八重山"),
 "KOH":   ("小浜島", 24.340, 123.975, 3.5, "八重山"),
 "TAK":   ("竹富島", 24.325, 124.088, 2.5, "八重山"),
 "KUR":   ("黒島", 24.240, 124.010, 3.0, "八重山"),
 "PNR":   ("新城島（パナリ）", 24.230, 123.945, 2.5, "八重山"),
 "HTR":   ("波照間島", 24.058, 123.785, 4.0, "八重山"),
 "HTM":   ("鳩間島", 24.475, 123.825, 2.0, "八重山"),
 "YON":   ("与那国島", 24.460, 122.990, 7.0, "八重山"),
 "MYK":   ("宮古島", 24.770, 125.330, 12.0, "宮古"),
 "IRB":   ("伊良部島", 24.830, 125.190, 5.0, "宮古"),
 "OKN_N": ("沖縄本島 北部", 26.700, 128.150, 22.0, "沖縄本島周辺"),
 "OKN_C": ("沖縄本島 中部（中城湾・泡瀬・金武・恩納）", 26.360, 127.830, 16.0, "沖縄本島周辺"),
 "OKN_S": ("沖縄本島 南部（糸満・那覇・知念）", 26.160, 127.700, 12.0, "沖縄本島周辺"),
 "KRM":   ("慶良間諸島", 26.200, 127.300, 12.0, "沖縄本島周辺"),
 "TNK":   ("渡名喜島・渡名喜沖", 26.370, 127.140, 8.0, "沖縄本島周辺"),
}

SPOTS = {
 # key: (表示名, lat, lng, 精度 high=場所がほぼ特定 / mid=地名レベル(±1km程度), エリアキー)
 "southgate":  ("サザンゲート（南ぬ浜町・サザンゲートブリッジ周辺）", 24.3330, 124.1530, "high", "ISG_C"),
 "port":       ("石垣港 離島ターミナル周辺", 24.3395, 124.1560, "high", "ISG_C"),
 "hamasaki":   ("浜崎町・浜崎マリーナ", 24.3378, 124.1455, "high", "ISG_C"),
 "yashima":    ("八島（八島町の護岸）", 24.3352, 124.1625, "mid", "ISG_C"),
 "tonoshiro":  ("登野城（漁港まわり）", 24.3405, 124.1705, "mid", "ISG_C"),
 "arakawa":    ("新川（新川漁港まわり）", 24.3440, 124.1385, "mid", "ISG_C"),
 "shinei":     ("新栄町", 24.3420, 124.1495, "mid", "ISG_C"),
 "maezato":    ("真栄里", 24.3445, 124.1935, "mid", "ISG_E"),
 "tadahama":   ("多田浜（宮良）", 24.3600, 124.2230, "mid", "ISG_E"),
 "shiraho":    ("白保", 24.3640, 124.2535, "mid", "ISG_E"),
 "inoda":      ("伊野田（伊野田漁港まわり）", 24.4705, 124.2850, "mid", "ISG_E"),
 "ibaruma":    ("伊原間", 24.5190, 124.2870, "mid", "ISG_N"),
 "akaishi":    ("明石", 24.5445, 124.2985, "mid", "ISG_N"),
 "hirakubo":   ("平久保", 24.5960, 124.3150, "mid", "ISG_N"),
 "hirano":     ("平野", 24.6040, 124.3270, "mid", "ISG_N"),
 "kuura":      ("久宇良", 24.5640, 124.2550, "mid", "ISG_N"),
 "nosoko":     ("野底", 24.4990, 124.2300, "mid", "ISG_N"),
 "kabira":     ("川平", 24.4610, 124.1480, "mid", "ISG_W"),
 "sukuji":     ("底地", 24.4555, 124.1395, "mid", "ISG_W"),
 "sakieda":    ("崎枝", 24.4270, 124.1060, "mid", "ISG_W"),
 "nagura":     ("名蔵・名蔵湾", 24.3960, 124.1380, "mid", "ISG_W"),
 "kannondo":   ("観音堂（富崎）", 24.3570, 124.1250, "mid", "ISG_W"),
 "fusaki":     ("フサキ（富崎）", 24.3645, 124.1290, "mid", "ISG_W"),
 # ダイビングポイント（ボートで潜る場所なので、だいたいの位置）
 "manta":      ("川平石崎 マンタスクランブル・マンタシティ（ダイビングポイント）", 24.4790, 124.1290, "mid", "ISG_W"),
 "yoshihara":  ("吉原沖（吉原アーチ・山原など ダイビングポイント）", 24.4700, 124.1650, "mid", "ISG_W"),
 "yonehara":   ("米原沖・米原ビーチ前（Wリーフ・キャンプ場前など）", 24.4620, 124.1900, "mid", "ISG_W"),
 "ogamizaki":  ("御神崎沖（ダイビングポイント）", 24.4530, 124.0760, "mid", "ISG_W"),
 "yarabuzaki": ("屋良部崎（ダイビングポイント）", 24.4270, 124.0690, "mid", "ISG_W"),
 "osaki":      ("大崎沖（ダイビングポイント）", 24.4100, 124.0930, "mid", "ISG_W"),
 "nagurabay":  ("名蔵湾 湾内（ダイビングポイント）", 24.4000, 124.1150, "mid", "ISG_W"),
 "itona":      ("伊土名沖（伊土名ドーム・伊土名水路）", 24.4900, 124.2250, "mid", "ISG_N"),
 "hirakubozaki": ("平久保崎 灯台下（ダイビングポイント）", 24.6110, 124.3200, "mid", "ISG_N"),
 "yonara":     ("ヨナラ水道（小浜島と西表島の間）", 24.3400, 123.9300, "mid", "KOH"),
 "miyarabay":  ("宮良湾（ダイビングポイント）", 24.3420, 124.2150, "mid", "ISG_E"),
 "uehara":     ("西表島 上原港", 24.4180, 123.7975, "high", "IRI"),
 "kohamaport": ("小浜港（スロープ・フェリーターミナル）", 24.3455, 123.9860, "high", "KOH"),
 "hosozaki":   ("小浜島 細崎", 24.3305, 123.9390, "mid", "KOH"),
 "nishisanbashi": ("竹富島 西桟橋", 24.3285, 124.0855, "high", "TAK"),
 "nikadori":   ("宮古島 荷川取漁港", 24.8065, 125.2785, "mid", "MYK"),
 "nagayama":   ("伊良部島 長山港", 24.8270, 125.1660, "mid", "IRB"),
 "toriike":    ("伊良部島 通り池", 24.8180, 125.1460, "mid", "IRB"),
 "atta":       ("熱田漁港（北中城村）", 26.3110, 127.8040, "mid", "OKN_C"),
 "awase":      ("泡瀬海岸", 26.3020, 127.8380, "mid", "OKN_C"),
 "kin":        ("金武海岸", 26.4480, 127.9250, "mid", "OKN_C"),
 "manzamo":    ("万座毛", 26.5055, 127.8505, "mid", "OKN_C"),
 "makiminato": ("牧港海岸", 26.2590, 127.7130, "mid", "OKN_C"),
 "hedo":       ("辺戸岬", 26.8710, 128.2640, "high", "OKN_N"),
 "ginama":     ("宜名真海岸", 26.8380, 128.2440, "mid", "OKN_N"),
 "shioya":     ("塩屋湾", 26.6640, 128.1180, "mid", "OKN_N"),
 "chinen":     ("知念海岸", 26.1640, 127.8150, "mid", "OKN_S"),
 "itomanikada":("糸満釣りいかだ", 26.1300, 127.6560, "mid", "OKN_S"),
 "nishizaki":  ("西崎（糸満）", 26.1380, 127.6620, "mid", "OKN_S"),
 "grukuzaki":  ("渡名喜島 グルク崎", 26.3740, 127.1380, "mid", "TNK"),
}

AN = "アングラーズ"
SH = "島つりぐ 検量記録"
SH1 = "https://shimaturigu.ti-da.net/"
SH2 = "https://shimaturigu.ti-da.net/index_2.html"
SH3 = "https://shimaturigu.ti-da.net/index_3.html"
SH4 = "https://shimaturigu.ti-da.net/index_4.html"
SH5 = "https://shimaturigu.ti-da.net/index_5.html"
RS = "琉球新報 釣り情報"

def an(i): return f"https://anglers.jp/catches/{i}"

RECORDS = f"""
2026-11-19|ムネアカ|64cm 3.82kg|ISG_W|kabira|{SH}|https://shimaturigu.ti-da.net/e13194613.html|
2026-11-21|ウムナガー|60cm 2.34kg|ISG_C|hamasaki|{SH}|https://shimaturigu.ti-da.net/e13194613.html|浜崎マリーナ
2026-11-21|トカジャー|68cm 4.28kg|ISG_C|hamasaki|{SH}|https://shimaturigu.ti-da.net/e13194613.html|浜崎マリーナ
2026-11-22|タマン|68.5cm 4.26kg|ISG_C|southgate|{SH}|https://shimaturigu.ti-da.net/e13194613.html|
2026-11-23|ガラサーミーバイ|49cm 2.68kg・47cm 2.3kg|ISG_E|inoda|{SH}|https://shimaturigu.ti-da.net/e13194613.html|
2026-11-23|ガラサーミーバイ|40〜47cm（3匹）|ISG||{SH}|https://shimaturigu.ti-da.net/e13194613.html|漁場の記載なし
2026-11-29|トカジャー|69.5cm 4.14kg|ISG_C|hamasaki|{SH}|https://shimaturigu.ti-da.net/e13194613.html|浜崎マリーナ
2026-11-30|アオリイカ|600g|ISG||{SH}|https://shimaturigu.ti-da.net/e13194613.html|漁場は「離島」
2026-11-28|カライワシ|90cm|ISG||{AN}|{an(8279379)}|最終日に釣れた（レディーフィッシュ）
2026-11-17|ギンガメアジ|21cm|ISG||{AN}|{an(8275011)}|フカセで表層
2026-11-17|ヒメツバメウオ|17cm|ISG||{AN}|{an(8274990)}|堤防。餌はイカゲソ
2026-11-01|ゴマモンガラ||ISG_C|southgate|{AN}|{an(8215165)}|
2026-10-30|ムラサメモンガラ||ISG||{AN}|{an(8215421)}|旅行中のエサ釣り（アサリ）
2026-10-29|コトヒキ||ISG||{AN}|{an(8215435)}|浅いサーフでルアー
2026-10-29|カスミアジ||ISG||{AN}|{an(8215449)}|30匹ほどがルアーを追尾（釣れたのは別の魚）
2026-10-17|ナミハタ|18cm|ISG||{AN}|{an(8175617)}|ワーム
2026-10-17|ホシミゾイサキ|41cm|ISG||{AN}|{an(8172052)}|ワーム
2026-10-13|アオヤガラ||ISG_C|southgate|{AN}|{an(8165106)}|サザンゲートブリッジの下をワームで
2026-10-13|ハマフエフキ||ISG||{AN}|{an(8163484)}|河口
2026-10-12|ユカタイシモチ||ISG||{AN}|{an(8163476)}|漁港
2026-10-12|カスリイシモチ||ISG||{AN}|{an(8163470)}|漁港
2026-10-12|アヤメエビス||ISG||{AN}|{an(8163466)}|漁港
2026-08-15|ホシミゾイサキ||ISG||{AN}|{an(8144337)}|
2026-09-16|マダラハタ|38cm|ISG||{AN}|{an(8144329)}|
2026-10-07|マクブ|38cm|ISG||{AN}|{an(8144300)}|
2026-09-20|ヤイトハタ|55cm|ISG||{AN}|{an(8088245)}|良型アーラミーバイが連発
2026-09-17|オニカマス||ISG||{AN}|{an(8079152)}|ナブラの正体
2026-09-18|ヤイトハタ|40cm|ISG||{AN}|{an(8079096)}|トップのドッグウォーク
2026-09-11|ハマフエフキ|47cm|ISG||{AN}|{an(8060370)}|
2026-09-04|マングローブジャック|30cm|ISG||{AN}|{an(8044981)}|本人ブログに「磯場で流れに乗せたら」とある
2026-09-02|ヤイトハタ|36cm|ISG_C|southgate|{AN}|{an(8042269)}|本人ブログに「サザンゲート辺りで」とある
2026-08-25|ゴマフエダイ|35cm|ISG||{AN}|{an(8022093)}|
2026-08-24|ボラ|47cm|ISG||{AN}|{an(8020679)}|フカセ
2026-08-16|オニカマス||ISG||{AN}|{an(7998884)}|
2026-03-07|ロウニンアジ|75cm|ISG||{AN}|https://anglers.jp/areas/434|ショアから初GT（アングラーズ人気投稿）
2026-04-21|バラフエダイ|83cm|ISG||{AN}|https://anglers.jp/areas/434|打ち込み 9.4kg（アングラーズ人気投稿）
2026-04-09|ナンヨウカイワリ|30cm|ISG||{AN}|https://anglers.jp/areas/434|連日ナンヨウカイワリが釣れた（アングラーズ人気投稿）
2024-09-03|タマン|65.5cm|ISG||{AN}|{an(6151813)}|打ち込み 3.2kg
2026-09-20|オオウナギ|150cm|IRI||{AN}|{an(8088241)}|川で大型テナガエビを捕食
2026-09-15|イシミーバイ||IRI||{AN}|{an(8074264)}|
2026-09-29|クロヒラアジ|51cm|IRI||{AN}|{an(8120535)}|
2026-08-04|クロヒラアジ|51cm|IRI||{AN}|{an(7966936)}|
2026-08-16|クロヒラアジ|43cm|IRI||{AN}|{an(8000287)}|
2026-09-09|マングローブジャック|50cm|IRI||{AN}|{an(8108072)}|
2026-08-12|ムネアカクチビ|48cm|IRI||{AN}|{an(7987012)}|
2026-09-15|マダラハタ|45cm|IRI||{AN}|{an(8075437)}|クランクベイト
2026-09-13|クチナジ|33cm|IRI||{AN}|{an(8075155)}|リーフエッジでルアー
2026-09-13|ヤマトビー|15cm|IRI||{AN}|{an(8075118)}|
2026-09-11|メッキ|20cm|IRI||{AN}|{an(8075101)}|
2026-09-11|ゴマフエダイ|38cm|IRI||{AN}|{an(8075086)}|干潮の磯
2026-08-12|キツネフエフキ|44cm|IRI||{AN}|{an(7987007)}|
2026-08-30|スジアラ|45cm|IRI||{AN}|{an(8036179)}|船のグルクン泳がせ
2026-11-08|タマン|59cm|IRI||{AN}|{an(8252869)}|夕方1時間ちょっとで6匹
2026-11-01|オニヒラアジ||IRI||{AN}|{an(8216374)}|夕マヅメ
2026-08-01|ヒメフエダイ|48cm|IRI||{AN}|{an(7960941)}|
2026-08-01|タマン|55cm|IRI||{AN}|{an(7960932)}|
2026-07-30|ヒメフエダイ|50cm|IRI||{AN}|{an(7954486)}|
2026-09-27|オオアオノメアラ|47cm|IRI||{AN}|{an(8116502)}|西表周辺ボートキャスティング
2026-07-29|ガーラ|49cm|KOH|kohamaport|{AN}|{an(7951001)}|港のスロープでミノー
2026-09-13|メッキ|35cm|KOH|kohamaport|{AN}|{an(8066748)}|港のスロープ。メッキの群れ
2026-09-17|ヨコスジフエダイ|32cm|KOH|kohamaport|{AN}|{an(8077177)}|いつものスロープ。生エビ
2026-11-01|メッキ|29cm|KOH||{AN}|{an(8225891)}|朝のスロープ
2026-10-28|メッキ|26cm|KOH||{AN}|{an(8202731)}|
2026-11-04|カマス|42cm|KOH||{AN}|{an(8225899)}|日の出から
2026-10-31|カマス|36cm|KOH||{AN}|{an(8209946)}|
2026-11-22|マダラハタ|37cm|KOH||{AN}|{an(8266189)}|
2026-09-04|カマス||TAK||{AN}|{an(8052210)}|
2026-09-02|アジ||TAK||{AN}|{an(8047017)}|
2026-11-03|ゴマモンガラ||YON||{AN}|{an(8223440)}|
2026-09-23|グルクン||YON||{AN}|{an(8101353)}|日暮れ前に連続
2026-09-13|グルクン||YON||{AN}|{an(8072927)}|
2026-11-18|グルクン||YON||{AN}|{an(8259789)}|イスズミも多数
2026-10-30|スジブダイ||YON||{AN}|{an(8223452)}|
2026-11-03|ヨコシマクロダイ||YON||{AN}|{an(8223436)}|
2024-10-20|キュウセン||TAK|nishisanbashi|{AN}|{an(6331370)}|西桟橋で夕方
2024-10-13|イシミーバイ|20cm|KOH||{AN}|{an(6298326)}|おかっぱり
2024-09-19|カマス||KOH||{AN}|{an(6210566)}|
2024-08-27|ヒイカ||KOH||{AN}|{an(6133033)}|
2026-11-06|クブシミ|1.62kg|ISG_C|yashima|{SH}|{SH1}|
2026-11-06|タマン|62cm 3.3kg|ISG_C|southgate|{SH}|{SH1}|
2026-11-15|タマン|58cm 2.46kg|ISG_C|yashima|{SH}|{SH1}|
2026-10-02|ロウニンアジ|95cm 12.75kg|ISG||{SH}|{SH1}|
2026-10-03|ムネアカ|58.5cm 2.2kg|ISG_E|maezato|{SH}|{SH1}|
2026-10-03|ナンヨウカイワリ|58cm 2.46kg|ISG_E||{SH}|{SH1}|漁場「東海岸」
2026-10-08|タマカイ|100cm 17.59kg|ISG_C|southgate|{SH}|{SH1}|
2026-10-15|カスミアジ|63cm 2.6kg|ISG_E|shiraho|{SH}|{SH1}|
2026-10-17|ウムナガー|74.5cm 4.78kg|ISG_W|kabira|{SH}|{SH1}|
2026-10-19|クルバニーアカジン|80cm 6.94kg|HTR||{SH}|{SH1}|
2026-09-13|ミーバイ|33.5cm|ISG_C|yashima|{SH}|{SH1}|
2026-09-13|ヤイトハタ|73.5cm 7.34kg|ISG_C|yashima|{SH}|{SH1}|
2026-09-20|タマン|69cm 4.2kg|ISG_E|tadahama|{SH}|{SH1}|
2026-09-20|マクブ|64cm 5.22kg|ISG_N||{SH}|{SH1}|漁場「北部」
2026-09-21|ウムナガー|64cm 3.08kg|ISG_W||{SH}|{SH1}|漁場「西海岸」
2026-09-25|ギンガメアジ|75cm 3.8kg|ISG_C|southgate|{SH}|{SH1}|
2026-09-26|GT|118cm 19.28kg|ISG_E|inoda|{SH}|{SH1}|
2026-09-27|グルクマ|42cm|ISG_C|tonoshiro|{SH}|{SH1}|
2026-09-27|ガーラ|125cm 28.12kg|ISG_E||{SH}|{SH1}|漁場「東海岸」
2026-09-29|ギンガメアジ|76cm 4.3kg|ISG_C|southgate|{SH}|{SH1}|
2026-09-27|ガーラ|78.5cm 3.54kg|ISG_C|southgate|{SH}|{SH1}|
2026-09-01|タマン|52cm|ISG_N|nosoko|{SH}|{SH1}|
2026-09-01|ムネアカ|48.5cm|ISG_N|nosoko|{SH}|{SH1}|
2026-09-03|アカナー|62.5cm 3.38kg|ISG_C|southgate|{SH}|{SH1}|
2026-09-05|ウムナガー|76cm 4.88kg|ISG_C|southgate|{SH}|{SH1}|
2026-09-08|リュウキュウスギ|80cm|ISG_C|southgate|{SH}|{SH1}|
2026-08-04|ウムナガー|74.5cm 4.54kg|ISG_N|kuura|{SH}|{SH1}|
2026-08-09|ガーラ|125cm 28.11kg|ISG_C|tonoshiro|{SH}|{SH1}|
2026-08-09|ガーラ|84.5cm 8kg|ISG_N|hirano|{SH}|{SH1}|
2026-08-11|タマン|50cm|ISG_W|fusaki|{SH}|{SH1}|
2026-08-16|ウムナガー|64.5cm|ISG_N|kuura|{SH}|{SH1}|
2026-08-17|メガネモチノウオ|115cm 24.72kg|ISG||{SH}|{SH1}|漁場「桜口」（場所未特定）
2026-08-25|タマン|63cm 3.14kg|ISG_W|kabira|{SH}|{SH1}|
2026-07-20|タマン|52.5cm|ISG_W||{SH}|{SH1}|漁場「西海岸」
2026-07-21|タマン|65.5cm 3.18kg|ISG_C|southgate|{SH}|{SH1}|
2026-07-28|ガーラ|120cm 22.17kg|ISG_E|shiraho|{SH}|{SH1}|
2026-07-31|ムネアカ|49cm|ISG_N|akaishi|{SH}|{SH1}|
2026-08-02|タマン|63cm|ISG_W|sukuji|{SH}|{SH1}|
2026-08-02|ムネアカ|50cm|ISG_W|sukuji|{SH}|{SH1}|
2026-08-02|アカジン|78cm 5.74kg|ISG||{SH}|{SH1}|
2026-08-02|シマアジ|91cm 7.6kg|ISG||{SH}|{SH1}|
2026-08-03|ミーバイ|58cm 3kg|ISG_W|kannondo|{SH}|{SH1}|
2026-06-19|ムネアカ|63cm 3.5kg|ISG_E|inoda|{SH}|{SH2}|
2026-06-19|タマン|65.5cm 3.34kg|ISG_E|inoda|{SH}|{SH2}|
2026-06-20|ガーラ|59.5cm|ISG_C|southgate|{SH}|{SH2}|
2026-06-23|タマン|51cm|ISG_E|shiraho|{SH}|{SH2}|
2026-06-29|ムネアカ|60cm|ISG_W|kabira|{SH}|{SH2}|
2026-06-29|カスミアジ|66.5cm 3.88kg|ISG_W|kabira|{SH}|{SH2}|
2026-06-30|ムネアカ|53.5cm|ISG_W|fusaki|{SH}|{SH2}|
2026-07-04|ウムナガー|65cm|ISG_W||{SH}|{SH2}|漁場「西海岸」
2026-07-14|タマン|60cm|ISG_C|southgate|{SH}|{SH2}|
2026-05-09|オーマチ|64cm|ISG_C|southgate|{SH}|{SH2}|
2026-05-16|カイワリ|65cm 3.84kg|ISG_C|southgate|{SH}|{SH2}|
2026-05-22|タマン|63cm 3.1kg|ISG_N|nosoko|{SH}|{SH2}|
2026-05-31|マクブ|46cm|ISG_C|yashima|{SH}|{SH2}|
2026-04-17|ムネアカ|54cm|ISG_W|kabira|{SH}|{SH2}|
2026-04-18|ガーラ|96cm 10.8kg|ISG_C|arakawa|{SH}|{SH2}|
2026-04-18|ウムナガー|61cm|ISG_W|kabira|{SH}|{SH2}|
2026-04-19|タマン|62.5cm|ISG_W|fusaki|{SH}|{SH2}|
2026-04-20|アカナー|77cm 7.8kg|ISG_N|ibaruma|{SH}|{SH2}|
2026-04-20|GT|112cm 19.1kg|ISG_N|ibaruma|{SH}|{SH2}|
2026-04-27|トカジャー|54cm|ISG_C|hamasaki|{SH}|{SH2}|
2026-05-09|バラフエダイ|81cm 8.3kg|ISG_C|southgate|{SH}|{SH2}|
2026-03-20|ガーラ|48cm|ISG_C|hamasaki|{SH}|{SH2}|
2026-03-21|タマン|51cm|ISG_C|arakawa|{SH}|{SH2}|
2026-03-21|ウムナガー|72cm 4kg|ISG_W|kabira|{SH}|{SH2}|
2026-03-21|コチ|64cm|ISG_C|arakawa|{SH}|{SH2}|
2026-03-22|ムネアカ|52cm|ISG_W|nagura|{SH}|{SH2}|
2026-03-22|マクブ|65cm 4.94kg|ISG_C|yashima|{SH}|{SH2}|
2026-03-26|タマン|54cm|ISG_N|ibaruma|{SH}|{SH2}|
2026-03-30|ウムナガー|72.5cm 4.52kg|ISG_W|nagura|{SH}|{SH2}|
2026-03-31|ガーラ|107cm 17.36kg|ISG_E|maezato|{SH}|{SH2}|
2026-03-03|ウムナガー|63cm|ISG_N||{SH}|{SH3}|漁場「北部」
2026-03-03|オニヒラアジ|63.5cm 6.88kg|ISG_N||{SH}|{SH3}|漁場「北部」
2026-03-06|ガーラ|120cm 23.85kg|ISG_N|akaishi|{SH}|{SH3}|
2026-03-08|カーシビー|72cm 6.1kg|ISG_C|southgate|{SH}|{SH3}|
2026-03-09|タマン|57.5cm|ISG_N|ibaruma|{SH}|{SH3}|
2026-03-16|マクブ|53cm 3.3kg|ISG_C|yashima|{SH}|{SH3}|
2026-03-10|トカジャー|67cm 4.78kg|ISG_N||{SH}|{SH3}|漁場「北部」
2026-03-13|コガネシマアジ|70cm 4.04kg|ISG_C|hamasaki|{SH}|{SH3}|
2026-02-21|ムネアカ|58cm|ISG_W|sakieda|{SH}|{SH3}|
2026-02-22|GT|103cm 15.56kg|ISG_C|arakawa|{SH}|{SH3}|
2026-02-24|タマン|61cm|ISG_N|ibaruma|{SH}|{SH3}|
2026-02-26|タマン|55cm|ISG_N|ibaruma|{SH}|{SH3}|
2026-02-27|カーエー|44.2cm 2.08kg|ISG_N||{SH}|{SH3}|漁場「北部」
2026-02-27|ムネアカ|66.5cm 4.5kg|ISG_W|sakieda|{SH}|{SH3}|
2026-03-01|タマン|49.5cm|ISG_N|kuura|{SH}|{SH3}|
2026-03-01|アオリイカ|700g|ISG_C|arakawa|{SH}|{SH3}|
2026-02-16|リュウキュウアカヒメジ|51.1cm|ISG||{SH}|{SH3}|漁場「石垣沖」
2026-02-17|タマン|64cm 3.88kg|ISG_W|nagura|{SH}|{SH3}|
2026-01-26|タマン|60cm|ISG_E|inoda|{SH}|{SH3}|
2026-01-28|アオリイカ|1.68kg|ISG_C|southgate|{SH}|{SH3}|
2026-01-29|タマン|62cm|ISG_W||{SH}|{SH3}|漁場「西海岸」
2026-01-31|ガラサーミーバイ|55cm 3.52kg|ISG_C|hamasaki|{SH}|{SH3}|
2026-02-02|タマン|62cm 3.22kg|ISG_W|sakieda|{SH}|{SH3}|
2026-01-12|アオリイカ|740g|ISG_W|sakieda|{SH}|{SH3}|
2026-01-12|クブシミ|2.24kg|ISG_W|sakieda|{SH}|{SH3}|
2026-01-17|クブシミ|3.16kg|ISG_N|hirakubo|{SH}|{SH3}|
2026-01-18|アオリイカ|940g|ISG_C|southgate|{SH}|{SH3}|
2025-12-21|シマアジ|36cm|ISG_C|hamasaki|{SH}|{SH3}|
2026-01-02|アオリイカ|720g|ISG_C|tonoshiro|{SH}|{SH3}|
2025-11-25|トカジャー|58cm|ISG_C|hamasaki|{SH}|{SH4}|
2025-11-25|コガネシマアジ|72.5cm 4.34kg|ISG_C|hamasaki|{SH}|{SH4}|
2025-12-05|トカジャー|46.5cm|ISG_E|inoda|{SH}|{SH4}|
2025-12-09|コガネシマアジ|61.5cm|ISG_C|hamasaki|{SH}|{SH4}|
2025-10-11|カライワシ|92cm|ISG_C|yashima|{SH}|{SH4}|
2025-11-09|オニヒラアジ|60.5cm|ISG_E|inoda|{SH}|{SH4}|
2025-11-09|コガネシマアジ|72.5cm 4.54kg|ISG_C|hamasaki|{SH}|{SH4}|
2025-11-17|トカジャー|63.5cm 3.5kg|ISG_C|southgate|{SH}|{SH4}|
2025-09-29|ウムナガー|69.5cm|ISG_E||{SH}|{SH4}|漁場「東海岸」
2025-10-02|ガーラ|95cm 11.36kg|ISG_W|nagura|{SH}|{SH4}|
2025-10-02|マクブ|63cm 4.64kg|ISG_C|port|{SH}|{SH4}|漁場「石垣港」
2025-10-02|アカジン|75.5cm 5.34kg|ISG_C|port|{SH}|{SH4}|漁場「石垣港」
2025-10-11|シルイユー|63cm|ISG||{SH}|{SH4}|漁場「石垣沖」
2025-09-06|タマン|70cm 4.3kg|ISG_C|southgate|{SH}|{SH4}|
2025-09-13|ガーラ|120cm 20.29kg|ISG_N||{SH}|{SH4}|漁場「北部」
2025-09-15|ガーラ|138cm 39.55kg|ISG_C|southgate|{SH}|{SH4}|
2025-09-20|ガーラ|127cm 29.26kg|ISG_C|arakawa|{SH}|{SH4}|
2025-08-16|オニヒラアジ|69cm|ISG_C|tonoshiro|{SH}|{SH4}|
2025-08-17|ガーラ|130cm 27.85kg|ISG_C|southgate|{SH}|{SH4}|
2025-08-23|カマジー|106cm 14.81kg|ISG_C|arakawa|{SH}|{SH4}|
2025-08-25|マクブ|64cm 5.4kg|ISG_E|inoda|{SH}|{SH4}|
2025-08-29|カスミアジ|76.5cm 4.64kg|ISG_C|yashima|{SH}|{SH4}|
2025-08-30|カーシビー|73cm 4.5kg|ISG_C|southgate|{SH}|{SH4}|
2025-08-31|ガーラ|117.5cm 25kg|ISG_C|yashima|{SH}|{SH4}|
2025-08-31|ガーラ|100.5cm 14.18kg|ISG_C|arakawa|{SH}|{SH4}|
2025-08-31|ウムナガー|72cm 4.24kg|ISG_N|nosoko|{SH}|{SH4}|
2025-09-01|GT|118cm 23.17kg|ISG_W|nagura|{SH}|{SH4}|
2025-08-14|タマン|71.5cm|ISG_C|southgate|{SH}|{SH4}|
2025-08-01|GT|110cm 19.92kg|ISG_C|southgate|{SH}|{SH4}|
2025-06-26|タマン|56.5cm|ISG_C|southgate|{SH}|{SH5}|
2025-06-27|タマン|52.5cm|ISG_C|tonoshiro|{SH}|{SH5}|
2025-06-28|テングハギ|32.5cm|ISG_C|tonoshiro|{SH}|{SH5}|
2025-06-28|ナミハタ|23cm|ISG_C|tonoshiro|{SH}|{SH5}|
2025-07-03|タマン|59.5cm|ISG_C|arakawa|{SH}|{SH5}|
2025-06-03|カーシビー|83cm 7.1kg|ISG_N|ibaruma|{SH}|{SH5}|
2025-06-15|カンムリブダイ|48cm|ISG_C|shinei|{SH}|{SH5}|
2025-06-15|タマン|57cm|ISG_W|kannondo|{SH}|{SH5}|
2025-06-22|キツネフエフキ|65cm|ISG_C|southgate|{SH}|{SH5}|
2025-05-24|ウムナガー|64cm|ISG_C|yashima|{SH}|{SH5}|
2025-05-27|ガーラ|115cm 23.05kg|ISG_E||{SH}|{SH5}|漁場「東海岸」
2025-05-25|カーエー|42.5cm|ISG_C|port|{SH}|{SH5}|
2025-05-25|カーエー|40cm|ISG_C|port|{SH}|{SH5}|漁場「ターミナル」
2025-05-25|カーエー|42cm|ISG_N||{SH}|{SH5}|漁場「北部」
2025-05-25|カーエー|45cm 2.44kg|ISG_C|yashima|{SH}|{SH5}|
2025-05-19|トカジャー|43.7cm|ISG_C|yashima|{SH}|{SH5}|
2025-05-22|タマン|49.5cm|ISG_N|nosoko|{SH}|{SH5}|
2025-04-19|ムネアカ|46.5cm|IRI||{SH}|{SH5}|
2025-04-19|ガーラ|85.5cm 6.3kg|ISG_E|inoda|{SH}|{SH5}|
2025-04-20|アオリイカ|900g|KOH||{SH}|{SH5}|
2025-04-22|マクブ|65cm 4.38kg|ISG_W|kannondo|{SH}|{SH5}|
2025-04-24|カスミアジ|80cm 7.68kg|ISG_C|southgate|{SH}|{SH5}|
2025-04-27|タマン|46cm|ISG_C|arakawa|{SH}|{SH5}|
2025-05-02|アオリイカ|2.5kg|ISG_C|yashima|{SH}|{SH5}|
2025-05-02|ガーラ|121cm 25.2kg|ISG_C|yashima|{SH}|{SH5}|
2026-02-02|タマン|50cm|ISG_C|port|ぱんだまんの釣りブログ|https://pandamanwp.com/kobanashi/1291/|離島ターミナル周辺でライトブッコミ（記事日付）
2026-02-02|ヤイトハタ|48cm|ISG_C|port|ぱんだまんの釣りブログ|https://pandamanwp.com/kobanashi/1291/|離島ターミナル周辺でライトブッコミ（記事日付）
2009-03-30|ムネアカクチビ|76cm 7.1kg|ISG_C|southgate|{RS}|https://ryukyushimpo.jp/news/prentry-143858.html|サザンゲート埋立地南側。当時の県記録（古い記録）
2026-11-18|アオリイカ||ISG||X（@poppafish2）|https://x.com/poppafish2/status/2122605325677437052|
2026-11-10|スジアラ||ISG||つり具のブンブン|https://bunbun-fishing.com/fishing/221356/|石垣島遠征 GTキャスティング（タカサゴ・ウメイロ等も）
2026-11-03|ロウニンアジ|約60cm|ISG||つり具のブンブン|https://bunbun-fishing.com/fishing/221374/|湾になったシャローフラット、満潮でも膝上の水深。PE0.6でGTをランディング（マゴチも）
2026-11-10|オオクチユゴイ||ISG||つり具のブンブン|https://bunbun-fishing.com/fishing/221377/|渓流のオーバーハング
2026-10-31|ミナミクロダイ|40cm|ISG||つり具のブンブン|https://bunbun-fishing.com/fishing/221104/|湾奥のシャローフラット（膝くらいの水深）。シャッドで底を巻く
2026-10-31|マゴチ||ISG||つり具のブンブン|https://bunbun-fishing.com/fishing/221104/|同じシャローフラット。膝下の水深でも60cm級が出るとのこと
2026-10-31|コトヒキ||ISG||つり具のブンブン|https://bunbun-fishing.com/fishing/221104/|同じシャローフラット
2026-10-31|オニカマス||ISG||つり具のブンブン|https://bunbun-fishing.com/fishing/221104/|同じシャローフラット
2026-10-31|ゴマフエダイ||ISG||つり具のブンブン|https://bunbun-fishing.com/fishing/221104/|同じシャローフラット
2026-11-04|ギンガメアジ||ISG||つり具のブンブン|https://bunbun-fishing.com/fishing/221090/|船からGTキャスティング
2026-11-04|シイラ||IRI||つり具のブンブン|https://bunbun-fishing.com/fishing/221071/|西表〜石垣 GTキャスティング便
2026-11-02|アカジン||ISG||ファミリーフィッシング悠（釣り船ブログ）|https://ameblo.jp/familyfishing-yuu/entry-12983407058.html|船の泳がせ（グルクンも）
2026-10-26|ムルー||ISG||ファミリーフィッシング悠（釣り船ブログ）|https://ameblo.jp/familyfishing-yuu/entry-12982775812.html|五目釣り。セミホウボウも
2026-11-29|ガーラ||ISG||X（@ukiwa85）|https://x.com/ukiwa85/status/2126827597443338480|
2026-11-24|チャイロマルハタ||ISG||X（@nunujirou）|https://x.com/nunujirou/status/2125002939291107704|カヤック。メッキ・ムラサメモンガラ・マングローブジャック・ミナミクロダイも
2026-11-05|ガーラ||ISG||Instagram|https://www.instagram.com/p/DfUiQTyHyiA/|大きめの漁港とサーフでルアー（ミーバイも）
2026-11-05|グルクン||ISG||ファミリーフィッシング悠（釣り船ブログ）|https://ameblo.jp/familyfishing-yuu/entry-12983716603.html|
2026-10-31|ガーラ||ISG||YouTube BI.channel|https://www.youtube.com/watch?v=EJmW0ZUYsN8|砂浜で
2026-10-08|アカジン||ISG||YouTube いそむつ|https://www.youtube.com/watch?v=hLbiIBRWGpw|ジギング
2026-10-08|ガーラ||ISG||X（@Ryo_ARX_7）|https://x.com/Ryo_ARX_7/status/2108072199458529525|チヌも
2026-10-06|ミーバイ||ISG||ファミリーフィッシング悠（釣り船ブログ）|https://ameblo.jp/familyfishing-yuu/entry-12980800412.html|ジギング
2026-10-30|グルクン||TAK||ファミリーフィッシング悠（釣り船ブログ）|https://ameblo.jp/familyfishing-yuu/entry-12983120265.html|石垣〜竹富沖
2026-09-29|ミナミクロダイ||ISG||YouTube 釣りボンバー|https://www.youtube.com/watch?v=08pvlB__bns|チニング
2026-09-15|アカナー||ISG||Instagram|https://www.instagram.com/p/DdRsTs_SY3E/|打ち込みタマン狙いで
2026-11-07|アカジン||IRI||X（@0420_jp 西表の船）|https://x.com/0420_jp/status/2119068653283094846|
2026-11-06|マングローブジャック||IRI||X（@namagusana）|https://x.com/namagusana/status/2118446669926969762|台風明け
2026-10-05|ウメイロ||IRI||X（@0420_jp 西表の船）|https://x.com/0420_jp/status/2106766259799175406|クルバニーアカジンも
2026-08-01|ガーラ|50cm|IRI|uehara|Instagram|https://www.instagram.com/reel/DbfS0KQSFzj/|上原港で大ボイル
2026-07-23|ウメイロ||IRI||X（@0420_jp 西表の船）|https://x.com/0420_jp/status/2080278154153971870|グルクン泳がせ
2026-06-23|メッキ||IRI||キャスティング釣果|https://castingnet.jp/shop/choka_detail.php?s=52&no=5260492|漁港・サーフ（ガーラ35〜58cm）
2026-06-23|オオクチユゴイ||IRI||キャスティング釣果|https://castingnet.jp/shop/choka_detail.php?s=52&no=5260526|河川・河口（ミナミクロダイも）
2026-04-14|ロウニンアジ||IRI||X（@polarbear8848）|https://x.com/polarbear8848/status/2044013620435267993|
2026-04-08|カンパチ||IRI||X（@0420_jp 西表の船）|https://x.com/0420_jp/status/2041865325516628022|港から20分
2026-03-15|ターポン||IRI||X（@kazamiiiii）|https://x.com/kazamiiiii/status/2033156838750113855|メッキ・ロウニンアジも
2026-03-31|マングローブジャック||IRI||Instagram|https://www.instagram.com/p/DWfcefNk8ew/|
2026-04-15|カンモンハタ||HTR||Instagram|https://www.instagram.com/p/DXHTtApE96o/|チャイロマルハタ・カスミアジ・イシミーバイも（黒島でも）
2026-10-15|GT||HTR||X（@kaitakufishing）|https://x.com/kaitakufishing/status/2110497999067726209|石垣・波照間GT釣行
2026-09-27|キハダマグロ||HTR||X（@queserasera_olg）|https://x.com/queserasera_olg/status/2104085098899624361|堤防
2024-08-20|ガーラ||HTR||つりぐのぞうさん|https://turigunozousan.ti-da.net/e12780275.html|大型ロウニンアジ（ヤマトビー・タマン・カイワリも）
2024-08-04|ガーラ||HTR||YouTube ハイサイ探偵団|https://www.youtube.com/watch?v=-XR02E10efk|沖堤防（ミーバイも）
2024-08-08|カスミアジ||HTR||YouTube ハイサイ探偵団|https://www.youtube.com/watch?v=6WaTUz47k4E|磯で泳がせ
2026-07-17|カスミアジ|80cm超|HTM||X（@VgxHD2xSsNGpSqx）|https://x.com/VgxHD2xSsNGpSqx/status/2077837705300550039|10kgオーバー
2024-08-30|アカジン||HTM||Instagram|https://www.instagram.com/p/C_S6_7tP5DD/|
2026-05-05|オニヒラアジ||KOH||YouTube You Da Fish|https://www.youtube.com/watch?v=fdNp_sbnQ5g|おかっぱり
2026-05-05|ミーバイ||KOH||YouTube You Da Fish|https://www.youtube.com/watch?v=J_wUbtgADdY|ボート（フエダイ・フエフキダイも）
2025-05-12|スジアラ||KOH||Instagram|https://www.instagram.com/p/DJi9rRETMTr/|リーフキャスティング
2024-08-20|カライワシ||KOH|kohamaport|Instagram|https://www.instagram.com/reel/C-4qtCUS-z3/|小浜島フェリーターミナル
2024-06-23|アジ||KOH||YouTube kaninice|https://www.youtube.com/watch?v=lXQpFV4TX70|堤防アジング
2025-09-19|カイワリ||TAK||YouTube 釣りボンバー|https://www.youtube.com/watch?v=VFcozGoD20g|ショアから
2025-10-16|オニヒラアジ||TAK||ホリホリ暮らし（ブログ）|https://ameblo.jp/p-pan/entry-12938810215.html|
2026-07-13|カンパチ||YON||YouTube XESTATV|https://www.youtube.com/watch?v=mSBVti4iC1c|ジギング
2026-08-13|カスミアジ||YON||X（@fishing_wave）|https://x.com/fishing_wave/status/2087882695129096326|アカナーも
2026-07-04|カジキ||YON||与那国島国際カジキ釣り大会（YouTube）|https://www.youtube.com/watch?v=CaupKXCG2uc|第37回大会
2026-06-14|カスミアジ||YON||X（@fishing_wave）|https://x.com/fishing_wave/status/2066066515359871157|メタルジグ
2026-05-22|クチナジ||YON||X（@FISHING_TOSHI）|https://x.com/FISHING_TOSHI/status/2057707845941112852|シャローリーフ
2026-05-22|アカジン||YON||X（@drpetcare）|https://x.com/drpetcare/status/2057371577407422886|
2026-04-17|カンモンハタ||YON||X（@islandfisher_s2）|https://x.com/islandfisher_s2/status/2045101743470739605|宿近くの漁港でライトゲーム（クロダイも）
2026-04-02|カンパチ||YON||Instagram|https://www.instagram.com/p/DWlTD7fieL6/|
2026-02-22|ナンヨウカイワリ||YON||X（@fishing_wave）|https://x.com/fishing_wave/status/2025526556198920498|カンモンハタも
2025-05-27|カスミアジ||YON||Instagram|https://www.instagram.com/p/DKI9UgUy7cY/|港でルアー（ガーラも）
2026-11-20|アオリイカ||MYK||X（@hibi_botty）|https://x.com/hibi_botty/status/2123326473050435666|
2026-11-06|アオリイカ||MYK||X（@islandfisher_s2）|https://x.com/islandfisher_s2/status/2118566306446557579|イシフエダイなども
2026-11-02|メッキ||MYK||Instagram|https://www.instagram.com/p/DfM2c1WSuGV/|ルアー
2026-10-31|ムネアカクチビ||MYK||Instagram|https://www.instagram.com/p/DfH9IqsSnVY/|夜釣り（タマンも）
2026-10-12|トカジャー||MYK||YouTube ぬかぬか|https://www.youtube.com/watch?v=zRnggC824-I|
2026-10-27|カンパチ||MYK||Instagram|https://www.instagram.com/reel/De_RrzkJ7Tl/|船
2026-09-25|カイワリ||MYK||YouTube ぬかぬか|https://www.youtube.com/watch?v=3Y0JVF4qBjI|夕日に向かってルアー
2026-09-22|ヤガラ||MYK||X（@islandfisher_s2）|https://x.com/islandfisher_s2/status/2101960357174780399|サーフ
2026-09-18|イシミーバイ||MYK||YouTube ぬかぬか|https://www.youtube.com/watch?v=_zufheEldHI|
2026-09-07|ムネアカクチビ||MYK||X（@islandfisher_s2）|https://x.com/islandfisher_s2/status/2096862786756477241|アオリイカも
2026-09-05|カンモンハタ||MYK||X（@islandfisher_s2）|https://x.com/islandfisher_s2/status/2096195340840169626|風裏の漁港
2026-09-01|ロウニンアジ||MYK||Instagram|https://www.instagram.com/p/DctGUYByg5m/|ルアー
2026-08-30|カスミアジ||MYK||X（@UmiMiyakojima）|https://x.com/UmiMiyakojima/status/2093609504541917685|アオリイカも
2026-08-29|ミナミクロダイ||MYK||YouTube つーさく|https://www.youtube.com/watch?v=lxftZcH7v4Q|漁港でルアー
2025-01-05|グルクマ||MYK|nikadori|YouTube チャトゥーラ|https://www.youtube.com/watch?v=kgL_TQhXtYc|荷川取漁港でフカセ
2026-03-10|ミナミクロダイ||IRB||YouTube つーさく|https://www.youtube.com/watch?v=pn1MKxFX26M|
2025-04-30|マクブ||IRB||YouTube チャトゥーラ|https://www.youtube.com/watch?v=FOonpFNwodc|フカセ（タマン・カーエー・ガーラも）
2025-03-11|カンパチ||IRB||Instagram|https://www.instagram.com/p/DHCdMT7SHtC/|船（ミーバイ・ムロアジも）
2025-01-12|カジキ||IRB|toriike|YouTube フィッシングシーサー宮古島|https://www.youtube.com/watch?v=l69SIbnjxAs|通り池で狙う（釣果の有無は動画内）
2024-12-29|グルクマ||IRB|nagayama|YouTube チャトラの休日|https://www.youtube.com/watch?v=9utKv0qgOBM|長山港
2024-10-15|アカナー||IRB||YouTube フィッシングシーサー宮古島|https://www.youtube.com/watch?v=nOKwkZ_lPhU|フカセ
2026-11-18|バショウカジキ|23kg|OKN_C||{RS}|https://ryukyushimpo.jp/news/entry-5617528.html|中城湾。浜漁港から出船、テンヤ
2026-11-21|チヌ|210g|OKN_N|shioya|{RS}|https://ryukyushimpo.jp/news/entry-5617528.html|がま磯大会 沖縄地区予選
2026-11-27|マクブ|4.9kg|OKN_S|nishizaki|{RS}|https://ryukyushimpo.jp/news/entry-5617528.html|記事見出しより（記事日付）
2026-11-18|ヤイトハタ|39.4kg|KRM||{RS}|https://ryukyushimpo.jp/news/entry-5608692.html|慶良間沖。グルクン泳がせ（オーマチ・アカジン・カツオも）
2026-11-04|クルバニーアカジン|86cm 6.8kg|TNK|grukuzaki|{RS}|https://ryukyushimpo.jp/sports/entry-5599552.html|磯。イスズミ入れ食い、カスミアジ・トカジャーも
2026-10-31|チンシラー|45.4cm|OKN_C|atta|{RS}|https://ryukyushimpo.jp/sports/entry-5591692.html|チヌ仕掛け
2026-11-01|タマン|70cm 4.09kg|OKN_C||{RS}|https://ryukyushimpo.jp/sports/entry-5591692.html|海中道路〜浜比嘉・平安座・宮城・伊計の大会 優勝魚
2026-10-30|ロウニンアジ|24kg|OKN_S|chinen|{RS}|https://ryukyushimpo.jp/sports/entry-5582886.html|記事日付
2026-10-23|バショウカジキ|271cm|OKN_C|manzamo|{RS}|https://ryukyushimpo.jp/sports/entry-5573427.html|記事日付。ルアー
2026-10-09|ロウニンアジ|125cm 29.65kg|OKN_C|kin|{RS}|https://ryukyushimpo.jp/sports/entry-5560163.html|堤防から打ち込み
2026-09-12|クルバニーアカジン|73.5cm 6.06kg|OKN_N|hedo|{RS}|https://ryukyushimpo.jp/sports/entry-5544637.html|荒磯で2匹
2026-09-20|ロウニンアジ|137cm 36.35kg|OKN_N|ginama|{RS}|https://ryukyushimpo.jp/sports/entry-5533058.html|荒磯でカツオの泳がせ
2026-09-26|タマン|66cm 3.55kg|OKN_C|awase|{RS}|https://ryukyushimpo.jp/sports/entry-5533058.html|バトルカップタマン王座決定戦 2位
2026-09-16|ナミフエダイ|64cm 4.98kg|KRM||{RS}|https://ryukyushimpo.jp/sports/entry-5523878.html|通称「奥武の6番」でフカセ（アカナー連発・オーマチも）
2026-08-24|オーマチ|93cm 8.7kg|OKN_S||{RS}|https://ryukyushimpo.jp/sports/entry-5517081.html|糸満沖の流し釣り（ムルー・シルイユーも）
2026-08-14|タマン|72cm 4.25kg|OKN_S|itomanikada|{RS}|https://ryukyushimpo.jp/play/entry-5507986.html|フカセ（ミーバイ55cmも）
2026-08-29|ロウニンアジ|127.5cm 25.4kg|OKN_C||{RS}|https://ryukyushimpo.jp/sports/entry-5498441.html|うるま市の海岸でタマン狙いに
2026-08-14|ミミジャー|1.2kg|TNK||{RS}|https://ryukyushimpo.jp/sports/entry-5488060.html|渡名喜沖の夜釣り（グルクン・タマン・ギンガメアジ・アカジンも）
2026-08-02|クルバニーアカジン|7.95kg|TNK||{RS}|https://ryukyushimpo.jp/sports/entry-5473758.html|スーガマー（渡名喜沖）の泳がせ（アカジン・オーマチも）
2026-08-06|ロウニンアジ|130cm 33kg|OKN_C|awase|{RS}|https://ryukyushimpo.jp/play/entry-5461409.html|打ち込み
2026-07-21|カマサー|165cm 22kg|KRM||{RS}|https://ryukyushimpo.jp/play/entry-5441939.html|磯「ナカチンジ」（ウメイロモドキ入れ食い）
2026-07-20|ロウニンアジ|130cm 31.85kg|OKN_C|makiminato|{RS}|https://ryukyushimpo.jp/play/entry-5419121.html|アオリイカを餌に
2026-07-17|タチウオ|180cm|OKN_C||{RS}|https://ryukyushimpo.jp/play/entry-5403345.html|恩納沖 水深300m
2026-07-04|ロウニンアジ|14.45kg|OKN_C|awase|{RS}|https://ryukyushimpo.jp/play/entry-5393679.html|打ち込み（タマン55cmも）
2026-07-05|オーマチ|7.04kg|TNK||{RS}|https://ryukyushimpo.jp/play/entry-5379914.html|グルクン釣り大会 大物賞（ウメイロモドキも）
2026-07-05|カイワリ|5.68kg|OKN_C||{RS}|https://ryukyushimpo.jp/play/entry-5379914.html|読谷沖
2026-06-27|チンシラー|50cm 2.19kg|OKN_C|awase|{RS}|https://ryukyushimpo.jp/play/entry-5363052.html|ガーラ狙いのワーム（ガーラ30〜40cmも）
2026-06-19|タマン|74.5cm 5.11kg|OKN_S||{RS}|https://ryukyushimpo.jp/play/entry-5340421.html|糸満海岸
"""


# 写真と、写っている背景のメモ（場所を自分で絞り込むための手がかり）。キーは記録のURL。
# basis: その記録の場所がどう決まったか（投稿文 / 写真 / 店の検量記録 など）
CF = "https://d2y21t85kjqjvu.cloudfront.net/result/"
EXTRA = {
 an(7998884): {"photo": CF+"10973182/41f25a24-14e0-4ef1-bf85-89332f155c06.jpg", "bg": "細かい白砂の砂浜の上。サーフかビーチ", "shallow": True},
 an(8020679): {"photo": CF+"11005543/30ab8aae-25d6-438b-84a4-59b61f47964c.jpg", "bg": "コンクリート護岸の上"},
 an(8022093): {"photo": CF+"11007597/3ea4f1fd-a6a3-4043-9e4b-0483709d9a04.jpg", "bg": "粗い砂・小石の地面（浜か岸の地面）"},
 an(8042269): {"photo": CF+"11037270/917e56cc-aebe-4236-8507-9560c5b8353a.jpg", "bg": "白い砂にサンゴ片と打ち上げ海藻。浜の上", "shallow": True, "basis": "本人のブログ（zuzu-days.blogspot.com）"},
 an(8044981): {"photo": CF+"11041177/ed54f96f-8c7d-4501-9eb3-99cb58865f1a.jpg", "bg": "泥をかぶった岩と礫。磯か河口付近の岩場", "shallow": True, "basis": "本人のブログ（zuzu-days.blogspot.com）"},
 an(8060370): {"photo": CF+"11063968/3214f018-ae83-4180-a8c9-45c8b1a61bd6.jpg", "bg": "夜、コンクリートの堤防・護岸"},
 an(8079096): {"photo": CF+"11091590/3f2f2445-7d2a-4a12-9e77-f965d4481cef.jpg", "bg": "穏やかな浅い入り江の砂浜に立ち込み。遠景に低い緑の林と対岸の砂浜。湾奥か河口のシャローに見える", "shallow": True},
 an(8079152): {"photo": CF+"11091668/37f738eb-e90d-4f7c-ac64-b7072cc4fb63.jpg", "bg": "赤茶色の土・砂利の地面"},
 an(8088245): {"photo": CF+"11104998/a3465527-dc6d-4759-b52a-fc5591a08868.jpg", "bg": "黒っぽい岩（フジツボ付き）の磯か消波ブロック"},
 an(8144300): {"photo": CF+"11187971/eb99ccee-c893-4e37-a6a4-50987b91b357.jpg", "bg": "コンクリート護岸"},
 an(8144329): {"photo": CF+"11188010/95e0d64a-d9e6-48de-9f64-e82e4bbc127b.jpg", "bg": "コンクリート護岸"},
 an(8144337): {"photo": CF+"11188018/6adc2b3d-2bd0-4242-ad3e-9e2eec5d4ecf.jpg", "bg": "灰色の石灰岩の岩の上、脇に草。自然の磯"},
 an(8163466): {"photo": CF+"11216044/d0f2ca3a-1a19-4ecb-9395-5eadce6d974b.jpg", "bg": "赤みのある骨材が混じった舗装（漁港の岸壁）。同じ日の3匹とも同じ舗装"},
 an(8163470): {"photo": CF+"11216050/0efb7849-9fdc-4b82-a9cf-0dc28487f4af.jpg", "bg": "赤みのある舗装（漁港の岸壁）"},
 an(8163476): {"photo": CF+"11216059/ae27363b-4749-4e4f-bba7-2bcb7f16df7c.jpg", "bg": "赤みのある舗装と草（漁港の岸壁の端）"},
 an(8163484): {"photo": CF+"11216070/d7b6ad8d-a143-4aa4-aee6-caa8005a3cd6.jpg", "bg": "夜、丸い小石の礫浜に緑の海藻。河口の礫浜", "shallow": True},
 an(8165106): {"photo": CF+"11218442/cab7ba08-eb18-49c6-8114-017ec3b081a1.jpg", "bg": "持ち帰り後の写真（背景の手がかりなし）", "basis": "投稿文（サザンゲートブリッジの下）"},
 an(8172052): {"photo": CF+"11228536/2dc565e4-c0b1-4481-bc67-ea198c8124fb.jpg", "bg": "夜、コンクリートの地面"},
 an(8175617): {"photo": CF+"11233680/e4b763ab-b980-45ce-a602-45b119fe7c14.jpg", "bg": "コンクリートの地面"},
 an(8215165): {"photo": CF+"11291795/9b767056-8ebe-4be3-b074-9806dec41cb8.jpg", "bg": "石積み護岸の足元に透明な浅場。背景に青いアーチ橋（サザンゲートブリッジに見える）と白い建物群", "shallow": True, "basis": "写真の背景（橋の形）から推定"},
 an(8215421): {"photo": CF+"11292185/5c420056-85da-420a-80e4-7d9d4e338a91.jpg", "bg": "白い砂浜の上", "shallow": True},
 an(8215435): {"photo": CF+"11292208/ed826fc5-fc1a-44b7-aad9-be4241d01114.jpg", "bg": "とても浅いサーフ。夕方、遠景に低い林の岬", "shallow": True},
 an(8215449): {"photo": CF+"11292229/46acc470-1e3e-4871-a46c-b88f15ed05a2.jpg", "bg": "粒の粗い岩かコンクリート"},
 an(8274990): {"photo": CF+"11380642/f1b6bdfa-b3b4-4622-8d94-47d006e18ba2.jpg", "bg": "夜、堤防のコンクリート"},
 an(8275011): {"photo": CF+"11380670/8d9f5d68-cabe-4655-8cea-4481a90cd623.jpg", "bg": "夜、堤防のコンクリート（ヒメツバメウオと同じ場所）"},
 an(8279379): {"photo": CF+"11387118/4bcf9c94-2e2e-4b1e-a802-6e1b53281e08.jpg", "bg": "夜、岸辺の草むらの上"},
 "https://bunbun-fishing.com/fishing/221104/": {"photo": "https://bunbun-fishing.com/wp/wp-content/uploads/2026/11/DSC_0002_BURST20261031141533043_COVER.jpg", "bg": "岸は枯れ草と低木、砂地に流木や枯れ枝、オレンジ色の落ち葉。湾奥で膝くらいの水深のフラット", "shallow": True},
 "https://bunbun-fishing.com/fishing/221374/": {"photo": "https://bunbun-fishing.com/wp/wp-content/uploads/2026/11/DSC_0000_BURST20261103152155618-rotated.jpg", "bg": "10/31と同じ湾のシャローフラット（本文より）", "shallow": True},
}
# ---- 目撃情報（ダイビング・シュノーケルで「〇〇がいた」）----
# 1行 = "日付(空=定番・日付なし)|生き物（、区切り）|エリア|スポット(空可)|情報源|URL|メモ|写真ファイル(あくあの時間のみ・空可)"
# 1行に書いた生き物は1種ずつ別の記録になる。ゲストの名前は載せない。
from urllib.parse import quote
AQ = "あくあの時間 ダイビングログ"
MD = "マリンダイビング 石垣島スポットガイド"
MDU = "https://marinediving.com/area/okinawa/ishigaki/divingspot/"
def aq(slug): return "https://aqua-diving.com/" + quote(slug) + "/"
AQIMG = "https://aqua-diving.com/wp-content/uploads/"
PN = "南ぬ島ダイブサイト ブログ"
def pn(slug): return "https://www.painushima-divesite.com/blog/" + slug + "/"
PNIMG = "https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/"
SIGHTINGS = f"""
2026-12-25|ハナゴンベ、デバスズメダイ、ウミガメ|ISG||{AQ}|{aq('当たってしまった天気予報')}|ポイント名の記載なし（北風強め・午前のみ。ミドリリュウグウウミウシも）|2026.12.25.01.jpg
2026-12-24|ハダカハオコゼ、オドリハゼ、ダンスゴビーシュリンプ、イソマグロ、ウミガメ|ISG_W||{AQ}|{aq('世間はクリスマスムードの中ダイビング')}|大崎・屋良部方面（ダンスゴビーシュリンプは巣作り中）|2026.12.24.01.jpg
2026-12-27|ハナミノカサゴ、ネッタイミノカサゴ、ワモンダコ|ISG_E|miyarabay|{PN}|{pn('%e9%80%9a%e7%a7%b0%e3%82%a2%e3%82%b3%e3%83%bc%e3%83%87%e3%82%a3%e3%82%aa%e3%83%b3')}|宮良湾コブコブランド|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC270011-840x630.jpg
2026-12-27|ハマクマノミ、カクレクマノミ、グルクン|ISG_E|miyarabay|{PN}|{pn('%e9%80%9a%e7%a7%b0%e3%82%a2%e3%82%b3%e3%83%bc%e3%83%87%e3%82%a3%e3%82%aa%e3%83%b3')}|宮良湾ハマクマノミ城|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC270023-840x630.jpg
2026-12-27|アオウミガメ、オニカサゴ|ISG_E|miyarabay|{PN}|{pn('%e9%80%9a%e7%a7%b0%e3%82%a2%e3%82%b3%e3%83%bc%e3%83%87%e3%82%a3%e3%82%aa%e3%83%b3')}|宮良ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC270073-840x630.jpg
2026-12-26|アカククリ、ワモンダコ、イソギンチャクエビ、クマノミ、セジロクマノミ、カクレクマノミ、ハマクマノミ|ISG_E||{PN}|{pn('16%e2%84%83%e3%81%af%e3%82%b7%e3%83%93%e3%83%ac%e3%81%be%e3%81%99%ef%bc%81%e3%80%80')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC260001-840x630.jpg
2026-12-25|セジロノドグロベラ、ハマクマノミ|ISG_E||{PN}|{pn('xmas%e3%81%afowd%e8%ac%9b%e7%bf%92')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC250016-840x630.jpg
2026-12-24|ネムリブカ|KUR||{PN}|{pn('%e3%82%af%e3%83%aa%e3%82%b9%e3%83%9e%e3%82%b9%e3%82%a4%e3%83%b4%e3%81%af%e9%bb%92%e5%b3%b6%e3%81%ae%e6%b5%b7%e3%81%a7')}|黒島カメパラ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC240024-840x630.jpg
2026-12-24|ノコギリダイ、ハナミノカサゴ|KUR||{PN}|{pn('%e3%82%af%e3%83%aa%e3%82%b9%e3%83%9e%e3%82%b9%e3%82%a4%e3%83%b4%e3%81%af%e9%bb%92%e5%b3%b6%e3%81%ae%e6%b5%b7%e3%81%a7')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC240175-840x630.jpg
2026-12-23|ナンヨウハギ、モンハナシャコ、ハタタテハゼ|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%81')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC230002-840x630.jpg
2026-12-23|アオウミガメ、アケボノハゼ、マンタ|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%81')}|黒島カメパラ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC230020-840x630.jpg
2026-12-22|ヤマブキハゼ、イロブダイ|ISG_W|osaki|{PN}|{pn('500%e6%9c%ac%e8%a8%98%e5%bf%b5%e3%83%80%e3%82%a4%e3%83%96')}|大崎ドロップ/ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC220015-840x630.jpg
2026-12-22|ハダカハオコゼ|ISG_W|osaki|{PN}|{pn('500%e6%9c%ac%e8%a8%98%e5%bf%b5%e3%83%80%e3%82%a4%e3%83%96')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/S__146759700_0-840x630.jpg
2026-12-21|グルクン、アオウミガメ、イソマグロ、クマノミ|ISG_E|miyarabay|{PN}|{pn('%e4%bd%93%e9%a8%93%e3%83%80%e3%82%a4%e3%83%93%e3%83%b3%e3%82%b0%ef%bc%86%e3%82%b7%e3%83%a5%e3%83%8e%e3%83%bc%e3%82%b1%e3%83%aa%e3%83%b3%e3%82%b0%e3%81%a7%e6%b5%b7%e3%81%b8')}|宮良湾ドロップ/トカキンの根（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/GOPR5211-720x630.jpg
2026-05-17|アオウミガメ、クマノミ|ISG_W|osaki|{PN}|{pn('%e3%81%93%e3%81%ae%e3%81%be%e3%81%be%e6%a2%85%e9%9b%a8%e6%98%8e%e3%81%91%ef%bc%9f%ef%bc%81')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5170053-840x630.jpg
2026-05-17|アカククリ、キンメモドキ、ハダカハオコゼ|ISG_W|osaki|{PN}|{pn('%e3%81%93%e3%81%ae%e3%81%be%e3%81%be%e6%a2%85%e9%9b%a8%e6%98%8e%e3%81%91%ef%bc%9f%ef%bc%81')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5170035-840x630.jpg
2026-05-17|アカネハナゴイ、キンギョハナダイ、ハダカハオコゼ、ウミウシカクレエビ、エンマゴチ、コブシメ|ISG_W|osaki|{PN}|{pn('%e3%81%93%e3%81%ae%e3%81%be%e3%81%be%e6%a2%85%e9%9b%a8%e6%98%8e%e3%81%91%ef%bc%9f%ef%bc%81')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5170077-840x630.jpg
2026-05-15|アカネハナゴイ、キンギョハナダイ、ウミウシカクレエビ|ISG_W|osaki|{PN}|{pn('%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1%e3%81%ae%e6%b1%82%e6%84%9b%e3%82%b7%e3%83%bc%e3%83%b3%e2%99%a1')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5150031-840x630.jpg
2026-05-15|アカククリ、キンメモドキ、イソギンチャクエビ|ISG_W|osaki|{PN}|{pn('%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1%e3%81%ae%e6%b1%82%e6%84%9b%e3%82%b7%e3%83%bc%e3%83%b3%e2%99%a1')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5150073-840x630.jpg
2026-05-15|アケボノハゼ、ニチリンダテハゼ、コブシメ|ISG_W|osaki|{PN}|{pn('%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1%e3%81%ae%e6%b1%82%e6%84%9b%e3%82%b7%e3%83%bc%e3%83%b3%e2%99%a1')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5150113-840x630.jpg
2026-05-14|ヨスジフエダイ、ホンソメワケベラ、スミレナガハナダイ、アオウミガメ、コブシメ|ISG_W|osaki|{PN}|{pn('%e7%be%bd%e3%81%b0%e3%81%9f%e3%81%8f%e3%82%a6%e3%83%9f%e3%82%a6%e3%82%b7')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5140027-840x630.jpg
2026-05-14|メガネモチノウオ、コバンザメ|ISG_W|manta|{PN}|{pn('%e7%be%bd%e3%81%b0%e3%81%9f%e3%81%8f%e3%82%a6%e3%83%9f%e3%82%a6%e3%82%b7')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5140059-840x630.jpg
2026-05-14|ユビエダハマサンゴ、コモンシコロサンゴ、ルリスズメダイ、クマノミ|ISG_W|nagurabay|{PN}|{pn('%e7%be%bd%e3%81%b0%e3%81%9f%e3%81%8f%e3%82%a6%e3%83%9f%e3%82%a6%e3%82%b7')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5140074-840x630.jpg
2026-05-13|コブシメ、ユビエダハマサンゴ|ISG_W|osaki|{PN}|{pn('%e6%bc%a2%e3%81%ae%e3%83%90%e3%83%88%e3%83%ab%e3%83%ad%e3%83%af%e3%82%a4%e3%82%a2%e3%83%ab%ef%bc%81')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5130020-840x630.jpg
2026-05-13|チンアナゴ、カクレクマノミ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e6%bc%a2%e3%81%ae%e3%83%90%e3%83%88%e3%83%ab%e3%83%ad%e3%83%af%e3%82%a4%e3%82%a2%e3%83%ab%ef%bc%81')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5130054-840x630.jpg
2026-05-13|ツムブリ、カスミアジ|ISG_W|yarabuzaki|{PN}|{pn('%e6%bc%a2%e3%81%ae%e3%83%90%e3%83%88%e3%83%ab%e3%83%ad%e3%83%af%e3%82%a4%e3%82%a2%e3%83%ab%ef%bc%81')}|屋良部崎コーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5130074-840x630.jpg
2026-05-12|カスミチョウチョウウオ、グルクン|TAK||{PN}|{pn('%e3%83%95%e3%82%a9%e3%83%88%e3%83%80%e3%82%a4%e3%83%96%ef%bd%9e')}|竹富南ビッグドロップオフ|
2026-05-12|リュウキュウイソバナ、キンメモドキ、スカシテンジクダイ、キンギョハナダイ|TAK||{PN}|{pn('%e3%83%95%e3%82%a9%e3%83%88%e3%83%80%e3%82%a4%e3%83%96%ef%bd%9e')}|竹富南ギャラクシー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/DJI_20260512125329_0016_D-840x630.jpg
2026-05-12|ハナミノカサゴ、スザクサラサエビ、ギンガハゼ、ヒレナガネジリンボウ、クマノミ|TAK||{PN}|{pn('%e3%83%95%e3%82%a9%e3%83%88%e3%83%80%e3%82%a4%e3%83%96%ef%bd%9e')}|竹富南トンガリの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5120078-840x630.jpg
2026-05-11|カシワハナダイ、モンハナシャコ、ハタタテハゼ|ISG_W|nagurabay|{PN}|{pn('%e7%a5%9d400dive')}|名蔵湾モエキュンランド|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5110017-840x630.jpg
2026-05-11|イシガキカエルウオ、ルリスズメダイ|ISG_W|nagurabay|{PN}|{pn('%e7%a5%9d400dive')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5110155-840x630.jpg
2026-05-11|アケボノハゼ|ISG_W|osaki|{PN}|{pn('%e7%a5%9d400dive')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5110286-840x630.jpg
2026-05-10|アカククリ、ロクセンスズメダイ、ハナミノカサゴ|ISG_W|nagurabay|{PN}|{pn('%e6%b9%be%e5%86%85%e3%81%ae%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ae%e6%a5%bd%e5%9c%92')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5100019-840x630.jpg
2026-05-10|アカネハナゴイ、キンギョハナダイ、オトヒメエビ、ナデシコカクレエビ|ISG_W|osaki|{PN}|{pn('%e6%b9%be%e5%86%85%e3%81%ae%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ae%e6%a5%bd%e5%9c%92')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5100044-840x630.jpg
2026-05-10|ネムリブカ、ハナミノカサゴ|ISG_W|osaki|{PN}|{pn('%e6%b9%be%e5%86%85%e3%81%ae%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ae%e6%a5%bd%e5%9c%92')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5100031-840x630.jpg
2026-05-09|ハマサンゴ、ツノダシ|ISG_E||{PN}|{pn('%e3%81%8a%e8%8a%b1%e3%81%ae%e3%82%88%e3%81%86%e3%81%aa')}|桜口インリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5090002-840x630.jpg
2026-05-07|アオウミガメ、チンアナゴ、カクレクマノミ|ISG_W|osaki|{PN}|{pn('%e3%83%88%e3%83%ac%e3%82%a4%e3%83%b3%e2%99%ac%e3%83%88%e3%83%ac%e3%82%a4%e3%83%b3%e2%99%ac')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5070009-840x630.jpg
2026-05-07|マンタ、グルクン|ISG_W|manta|{PN}|{pn('%e3%83%88%e3%83%ac%e3%82%a4%e3%83%b3%e2%99%ac%e3%83%88%e3%83%ac%e3%82%a4%e3%83%b3%e2%99%ac')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5070044-840x630.jpg
2026-05-06|ナンヨウハギ、タイマイ、ゴシキエビ、ネッタイミノカサゴ、アオウミガメ|KUR||{PN}|{pn('gw%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%af%e9%80%8f%e8%a6%96%e5%ba%a630%ef%bd%9e40%ef%bd%8d')}|黒島タートルリーフ/V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5060007-840x630.jpg
2026-05-06|クマノミ、ノコギリダイ、マンタ、ネムリブカ|PNR||{PN}|{pn('gw%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%af%e9%80%8f%e8%a6%96%e5%ba%a630%ef%bd%9e40%ef%bd%8d')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5060041-840x630.jpg
2026-05-05|ネムリブカ、ハナミノカサゴ、ナンヨウハギ、アオウミガメ|KUR||{PN}|{pn('%ef%bd%87%ef%bd%97%e7%b5%82%e7%9b%a4%e3%81%93%e3%81%a9%e3%82%82%e3%81%ae%e6%97%a5')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5050009-840x630.jpg
2026-05-05|バラクーダ、カスミチョウチョウウオ、グルクン、マンタ、アカマツカサ|KUR||{PN}|{pn('%ef%bd%87%ef%bd%97%e7%b5%82%e7%9b%a4%e3%81%93%e3%81%a9%e3%82%82%e3%81%ae%e6%97%a5')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5050035-840x630.jpg
2026-05-04|クマノミ、オジサン、ヒレボシミノカサゴ|ISG_E||{PN}|{pn('gw%e3%81%ab%e6%a2%85%e9%9b%a8%e5%85%a5%e3%82%8a%e3%81%ae%e7%9f%b3%e5%9e%a3%e5%b3%b6')}|桜口/釜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5040005-840x630.jpg
2026-05-03|ホンソメワケベラ、コクテンフグ、カクレクマノミ|KOH||{PN}|{pn('%e4%b9%85%e3%80%85%e7%99%bb%e5%a0%b4%e3%82%af%e3%83%a9%e3%82%ab%e3%82%b1%e3%83%81%e3%83%a7%e3%82%a6')}|カヤマ北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5030016-840x630.jpg
2026-05-03|セジロクマノミ、チョウチョウウオ|KOH||{PN}|{pn('%e4%b9%85%e3%80%85%e7%99%bb%e5%a0%b4%e3%82%af%e3%83%a9%e3%82%ab%e3%82%b1%e3%83%81%e3%83%a7%e3%82%a6')}|ドルフィンケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5030035-840x630.jpg
2026-05-02|デバスズメダイ|TAK||{PN}|{pn('%ef%bc%98%e4%b8%a1%e7%b7%a8%e6%88%90%e3%83%9e%e3%83%b3%e3%82%bf%e3%83%88%e3%83%ac%e3%82%a4%e3%83%b3')}|竹富島ポリンキー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5020015-840x630.jpg
2026-05-02|ユビエダハマサンゴ、コブシメ|ISG_W|osaki|{PN}|{pn('%ef%bc%98%e4%b8%a1%e7%b7%a8%e6%88%90%e3%83%9e%e3%83%b3%e3%82%bf%e3%83%88%e3%83%ac%e3%82%a4%e3%83%b3')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/DJI_20260502123416_0031_D-840x630.jpg
2026-05-02|マンタ|ISG_W|manta|{PN}|{pn('%ef%bc%98%e4%b8%a1%e7%b7%a8%e6%88%90%e3%83%9e%e3%83%b3%e3%82%bf%e3%83%88%e3%83%ac%e3%82%a4%e3%83%b3')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5020051-840x630.jpg
2026-05-01|アオウミガメ、ナンヨウハギ、クマノミ、イシガキカエルウオ|KUR||{PN}|{pn('5%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88%e2%98%86%e5%bd%a1')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5010053-840x630.jpg
2026-05-01|ハナゴンベ、カノコイセエビ、モンツキカエルウオ|KUR||{PN}|{pn('5%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88%e2%98%86%e5%bd%a1')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5010067-840x630.jpg
2026-05-01|アオギハゼ|KUR||{PN}|{pn('5%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88%e2%98%86%e5%bd%a1')}|黒島仲本ケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5010111-840x630.jpg
2026-04-30|チンアナゴ、アマミスズメダイ、スカシテンジクダイ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%8d%97%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%b8')}|竹富島ガーデン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4300007-840x630.jpg
2026-04-30|スカシテンジクダイ、キンセンイシモチ、カシワハナダイ、タテジマキンチャクダイ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%8d%97%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%b8')}|竹富島ブラックパール南|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4300041-840x630.jpg
2026-04-30|ウメイロモドキ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%8d%97%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%b8')}|竹富島シャークホーム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4300080-840x630.jpg
2026-04-29|コブシメ|TAK||{PN}|{pn('%e7%a5%9e%e7%a7%98%e3%81%ae%e7%9e%ac%e9%96%93%e2%98%86%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1%e3%81%ae%e3%83%8f%e3%83%83%e3%83%81%e3%82%a2%e3%82%a6%e3%83%88')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/DJI_20260429094003_0004_D-840x630.jpg
2026-04-29|マンタ、ウミガメ|ISG_W|manta|{PN}|{pn('%e7%a5%9e%e7%a7%98%e3%81%ae%e7%9e%ac%e9%96%93%e2%98%86%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1%e3%81%ae%e3%83%8f%e3%83%83%e3%83%81%e3%82%a2%e3%82%a6%e3%83%88')}|川平石崎マンタステーション|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4290097-840x630.jpg
2026-04-28|アケボノハゼ、スミレナガハナダイ、ニチリンダテハゼ、アオギハゼ|ISG_W|osaki|{PN}|{pn('%e3%83%92%e3%83%ac%e5%85%a8%e9%96%8b%e3%81%ab%e3%83%a2%e3%82%a8%e3%82%ad%e3%83%a5%e3%83%b3%e2%99%a1')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4280103r-840x630.jpg
2026-04-28|モエギハゼ|ISG_W|nagurabay|{PN}|{pn('%e3%83%92%e3%83%ac%e5%85%a8%e9%96%8b%e3%81%ab%e3%83%a2%e3%82%a8%e3%82%ad%e3%83%a5%e3%83%b3%e2%99%a1')}|名蔵湾モエキュンランド|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4280228-840x630.jpg
2026-04-27|コブシメ、アマミスズメダイ、ナンヨウハギ、ハナゴイ、ハナミノカサゴ、ウミガメ、イシガキカエルウオ|KUR||{PN}|{pn('%e9%80%8f%e8%a6%96%e5%ba%a650%ef%bd%8d%ef%bc%81%ef%bc%9f')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4270016-803x630.jpg
2026-04-27|ハナゴンベ、ナデシコカクレエビ|KUR||{PN}|{pn('%e9%80%8f%e8%a6%96%e5%ba%a650%ef%bd%8d%ef%bc%81%ef%bc%9f')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4270068-473x630.jpg
2026-04-27|マンタ、モンツキカエルウオ|PNR||{PN}|{pn('%e9%80%8f%e8%a6%96%e5%ba%a650%ef%bd%8d%ef%bc%81%ef%bc%9f')}|新城島ビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4270129-473x630.jpg
2026-04-26|アオウミガメ、カクレクマノミ、チンアナゴ、ヒレナガネジリンボウ、ハナヒゲウツボ|ISG_W|osaki|{PN}|{pn('%e6%8a%b1%e5%8d%b5%e4%b8%ad%e3%81%ae%e3%82%ad%e3%83%b3%e3%83%81%e3%83%a3%e3%82%af%e3%82%ac%e3%83%8b')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4260001-840x630.jpg
2026-04-26|アカネハナゴイ、キンギョハナダイ、ナデシコカクレエビ|ISG_W|osaki|{PN}|{pn('%e6%8a%b1%e5%8d%b5%e4%b8%ad%e3%81%ae%e3%82%ad%e3%83%b3%e3%83%81%e3%83%a3%e3%82%af%e3%82%ac%e3%83%8b')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/DJI_20260426111313_0055_D-840x630.jpg
2026-04-26|キミオコゼ|ISG_E||{PN}|{pn('%e6%8a%b1%e5%8d%b5%e4%b8%ad%e3%81%ae%e3%82%ad%e3%83%b3%e3%83%81%e3%83%a3%e3%82%af%e3%82%ac%e3%83%8b')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4260100-473x630.jpg
2026-04-25|アオウミガメ、ナンヨウハギ、ハナミノカサゴ|KUR||{PN}|{pn('%e5%be%85%e6%9c%9b%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%ef%bd%9e')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4250001-840x630.jpg
2026-04-25|アカマツカサ|KUR||{PN}|{pn('%e5%be%85%e6%9c%9b%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%ef%bd%9e')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4250033-840x630.jpg
2026-04-25|オオアカホシサンゴガニ、クマノミ、マンタ|PNR||{PN}|{pn('%e5%be%85%e6%9c%9b%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%ef%bd%9e')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4250061-840x630.jpg
2026-04-24|ハマクマノミ、コブシメ、アオウミガメ|ISG_W|osaki|{PN}|{pn('happy%e2%99%a1honey%e2%99%a1-moon')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4240043-840x630.jpg
2026-04-21|デバスズメダイ、イソギンチャクエビ、マダラエイ|ISG_E||{PN}|{pn('%e6%b0%b4%e5%ba%95%e3%81%ab%e5%a4%a7%e3%81%8d%e3%81%aa%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4')}|桜口インリーフ/アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4210024-840x630.jpg
2026-04-21|セジロクマノミ、クマノミ|ISG_E||{PN}|{pn('%e6%b0%b4%e5%ba%95%e3%81%ab%e5%a4%a7%e3%81%8d%e3%81%aa%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/DJI_20260421144749_0004_D-840x630.jpg
2026-04-20|マンタ|ISG_W|manta|{PN}|{pn('%e8%a8%885%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%a8')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4200069-840x630.jpg
2026-04-19|アオウミガメ|KUR||{PN}|{pn('%e3%82%af%e3%83%aa%e3%83%bc%e3%83%8b%e3%83%b3%e3%82%b0%e3%82%b9%e3%83%86%e3%83%bc%e3%82%b7%e3%83%a7%e3%83%b3%e3%81%a7')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4190004-840x630.jpg
2026-04-19|カノコイセエビ|KUR||{PN}|{pn('%e3%82%af%e3%83%aa%e3%83%bc%e3%83%8b%e3%83%b3%e3%82%b0%e3%82%b9%e3%83%86%e3%83%bc%e3%82%b7%e3%83%a7%e3%83%b3%e3%81%a7')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4190026-840x630.jpg
2026-04-19|ノコギリダイ、マンタ|PNR||{PN}|{pn('%e3%82%af%e3%83%aa%e3%83%bc%e3%83%8b%e3%83%b3%e3%82%b0%e3%82%b9%e3%83%86%e3%83%bc%e3%82%b7%e3%83%a7%e3%83%b3%e3%81%a7')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4190012-840x630.jpg
2026-04-16|コブシメ、ユビエダハマサンゴ、ハマサンゴ、ネッタイミノカサゴ、ウミガメ|ISG_W|osaki|{PN}|{pn('%e5%b8%b0%e6%b8%af%e6%99%82%e3%81%ab%e3%82%a4%e3%83%ab%e3%82%ab%e7%99%bb%e5%a0%b4%e3%81%ae%e3%82%b5%e3%83%97%e3%83%a9%e3%82%a4%e3%82%ba')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4160011-840x630.jpg
2026-04-16|マンタ|ISG_W|manta|{PN}|{pn('%e5%b8%b0%e6%b8%af%e6%99%82%e3%81%ab%e3%82%a4%e3%83%ab%e3%82%ab%e7%99%bb%e5%a0%b4%e3%81%ae%e3%82%b5%e3%83%97%e3%83%a9%e3%82%a4%e3%82%ba')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4160051-840x630.jpg
2026-04-15|アオウミガメ、カクレクマノミ、ハマクマノミ、グルクン、ハナゴイ|ISG_W|ogamizaki|{PN}|{pn('%ef%bc%95%e6%9e%9a%e3%81%a7%e3%83%9b%e3%83%90%e3%83%aa%e3%83%b3%e3%82%b0%ef%bc%81')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4150005-840x630.jpg
2026-04-15|ハナゴイ、アカマツカサ、ツバメタナバタウオ、アオギハゼ|ISG_W|sakieda|{PN}|{pn('%ef%bc%95%e6%9e%9a%e3%81%a7%e3%83%9b%e3%83%90%e3%83%aa%e3%83%b3%e3%82%b0%ef%bc%81')}|崎枝ビッグアーチ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4150029-840x630.jpg
2026-04-15|マンタ|ISG_W|manta|{PN}|{pn('%ef%bc%95%e6%9e%9a%e3%81%a7%e3%83%9b%e3%83%90%e3%83%aa%e3%83%b3%e3%82%b0%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4150094-473x630.jpg
2026-04-14|センジュイソギンチャク、カクレクマノミ、モンツキカエルウオ|ISG_W|ogamizaki|{PN}|{pn('%e6%b5%b7%e5%ba%95%e3%81%8b%e3%82%89%e6%b9%a7%e3%81%8f')}|御神崎灯台北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4140009-840x630.jpg
2026-04-14|クマノミ、マンタ|ISG_W|manta|{PN}|{pn('%e6%b5%b7%e5%ba%95%e3%81%8b%e3%82%89%e6%b9%a7%e3%81%8f')}|川平石崎マンタシティの西|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4140023-840x630.jpg
2026-04-13|ニセアカホシカクレエビ、デバスズメダイ|TAK||{PN}|{pn('%e3%83%89%e3%83%89%e3%83%89%e3%83%bc%e3%83%b3%e3%81%a8%e3%83%9e%e3%83%b3%e3%82%bf')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4130018-473x630.jpg
2026-04-13|キンギョハナダイ、アカネハナゴイ、ハナゴイ、クマノミ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%83%89%e3%83%89%e3%83%89%e3%83%bc%e3%83%b3%e3%81%a8%e3%83%9e%e3%83%b3%e3%82%bf')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4130078-840x630.jpg
2026-04-13|マンタ|ISG_W|manta|{PN}|{pn('%e3%83%89%e3%83%89%e3%83%89%e3%83%bc%e3%83%b3%e3%81%a8%e3%83%9e%e3%83%b3%e3%82%bf')}|川平石崎マンタシティの西|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4130119-840x630.jpg
2026-04-12|コモンシコロサンゴ、クロオビアトヒキテンジクダイ、コブシメ|TAK||{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%ef%bc%86%e6%b8%a9%e6%b3%89')}|竹富北ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/DJI_20260412093343_0010_D-840x630.jpg
2026-04-12|イソギンチャクエビ|TAK||{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%ef%bc%86%e6%b8%a9%e6%b3%89')}|竹富島海底温泉|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4120053-840x630.jpg
2026-04-11|マンタ|ISG_W|manta|{PN}|{pn('%e3%83%93%e3%82%ae%e3%83%8a%e3%83%bc%e3%82%ba%e3%83%a9%e3%83%83%e3%82%af%ef%bc%81')}|川平石崎マンタシティの隣（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/DJI_20260411142945_0013_D-473x630.jpg
2026-04-10|ニセゴイシウツボ、ホンソメワケベラ、キンギョハナダイ、アカネハナゴイ、クマノミ、ハナゴイ|ISG_W|osaki|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%e3%83%88%e3%83%ac%e3%82%a4%e3%83%b3%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4100004-840x630.jpg
2026-04-10|マンタ|ISG_W|manta|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%e3%83%88%e3%83%ac%e3%82%a4%e3%83%b3%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4100016-840x630.jpg
2026-04-09|デバスズメダイ、テングカワハギ、コブシメ、オニカサゴ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%b3%b6%e3%81%ae%e3%82%b5%e3%83%b3%e3%82%b4%e3%83%9d%e3%82%a4%e3%83%b3%e3%83%88%e3%81%b8')}|竹富北ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4090013-840x630.jpg
2026-04-08|ハナミノカサゴ、アオウミガメ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%83%96%e3%83%ab%e3%83%bc%e3%81%aa%e6%b5%b7%e3%81%a7')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4080015-840x630.jpg
2026-04-08|ハナゴンベ、ナデシコカクレエビ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%83%96%e3%83%ab%e3%83%bc%e3%81%aa%e6%b5%b7%e3%81%a7')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4080024-840x630.jpg
2026-04-08|モンツキカエルウオ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%83%96%e3%83%ab%e3%83%bc%e3%81%aa%e6%b5%b7%e3%81%a7')}|黒島V字ドロップ（浅場）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4080053-840x630.jpg
2026-04-07|アカメハゼ、ミナミギンポ|ISG_W|nagurabay|{PN}|{pn('%e3%82%af%e3%83%ad%e3%82%af%e3%83%9e%e7%99%bb%e5%a0%b4')}|名蔵湾センターリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4070037-1-840x630.jpg
2026-04-07|ハタタテダイ、スカシテンジクダイ、ハタタテハゼ、カエルアンコウ|ISG_W|osaki|{PN}|{pn('%e3%82%af%e3%83%ad%e3%82%af%e3%83%9e%e7%99%bb%e5%a0%b4')}|大崎ウミカラマツの根/ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4070056-473x630.jpg
2026-04-06|ヒメアイゴ、テングカワハギ、チョウチョウウオ、コブシメ、デバスズメダイ|TAK||{PN}|{pn('%e6%a5%b5%e4%b8%8a%e3%82%b5%e3%83%b3%e3%82%b4%e3%83%9d%e3%82%a4%e3%83%b3%e3%83%88%e3%81%b8')}|竹富北ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/DJI_20260406124722_0021_D-1-840x630.jpg
2026-04-03|オトヒメエビ、ウミウシカクレエビ|ISG_W|osaki|{PN}|{pn('%e7%8b%99%e3%81%84%e7%9a%84%e4%b8%ad')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4030021-840x630.jpg
2026-04-03|アカククリ、カスミアジ、ハダカハオコゼ|ISG_W|osaki|{PN}|{pn('%e7%8b%99%e3%81%84%e7%9a%84%e4%b8%ad')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4030074-840x630.jpg
2026-04-03|マンタ、コバンザメ|ISG_W|manta|{PN}|{pn('%e7%8b%99%e3%81%84%e7%9a%84%e4%b8%ad')}|川平石崎マンタロード|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4030114-840x630.jpg
2026-04-02|クマノミ、コモンシコロサンゴ、ヨスジフエダイ、ノコギリダイ、ウケグチイットウダイ、デバスズメダイ、ユビエダハマサンゴ、コブシメ|TAK||{PN}|{pn('%e3%83%80%e3%82%a4%e3%83%90%e3%83%bc%e3%81%ae%e7%9c%9f%e4%b8%8a%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf')}|竹富島ジャガイモ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4020002-840x630.jpg
2026-04-02|ハナゴイ|KUR||{PN}|{pn('%e3%83%80%e3%82%a4%e3%83%90%e3%83%bc%e3%81%ae%e7%9c%9f%e4%b8%8a%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4020042-840x630.jpg
2026-04-02|マンタ|PNR||{PN}|{pn('%e3%83%80%e3%82%a4%e3%83%90%e3%83%bc%e3%81%ae%e7%9c%9f%e4%b8%8a%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/P4020073-840x630.jpg
2026-04-01|アカマツカサ、ツバメタナバタウオ、アオギハゼ、クマノミ|TAK||{PN}|{pn('%ef%bc%94%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88%e3%81%a7%e3%81%99%ef%bc%81')}|竹富北ジャガリコ/桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/04/DJI_20260401142902_0022_D-840x630.jpg
2026-03-31|リュウキュウキッカサンゴ、ハマクマノミ、ハナゴイ|ISG_W|ogamizaki|{PN}|{pn('3%e6%9c%88%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%ae%e3%83%ad%e3%82%b0')}|御神崎コーラルウエーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/DJI_20260331102200_0007_D-840x630.jpg
2026-03-31|ツバメタナバタウオ|ISG_W|sakieda|{PN}|{pn('3%e6%9c%88%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%ae%e3%83%ad%e3%82%b0')}|崎枝ビッグアーチ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/DJI_20260331114443_0013_D-840x630.jpg
2026-03-31|クマノミ|ISG_W|manta|{PN}|{pn('3%e6%9c%88%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%ae%e3%83%ad%e3%82%b0')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/DJI_20260331135809_0018_D-840x630.jpg
2026-03-30|アオギハゼ|TAK||{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%e5%a4%a9%e5%9b%bd')}|竹富島コーラルヘブン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3300037-840x630.jpg
2026-03-30|コモンシコロサンゴ、デバスズメダイ、テングハギ|TAK||{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%e5%a4%a9%e5%9b%bd')}|竹富島ジャガリコの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3300052-840x630.jpg
2026-03-28|ユビエダハマサンゴ、ハマサンゴ、ヒレグロコショウダイ|ISG_E||{PN}|{pn('%e5%8d%97%e5%9b%bd%e3%81%a7owd%e8%ac%9b%e7%bf%92')}|桜口インリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/DJI_20260328091830_0014_D-840x630.jpg
2026-03-27|クマノミ、ユビエダハマサンゴ、コブシメ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e7%94%9f%e7%89%a9%e3%81%ae%e5%ae%9d%e5%ba%ab')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3270002-840x630.jpg
2026-03-27|クレナイニセスズメ、クマノミ、ナデシコカクレエビ、アケボノハゼ、ニチリンダテハゼ|ISG_W|osaki|{PN}|{pn('%e7%94%9f%e7%89%a9%e3%81%ae%e5%ae%9d%e5%ba%ab')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3270052-840x630.jpg
2026-03-27|ハマサンゴ、アカククリ、ノコギリダイ、アマミスズメダイ、ヒレボシミノカサゴ、ヒレナガネジリンボウ、ハダカハオコゼ|ISG_W|osaki|{PN}|{pn('%e7%94%9f%e7%89%a9%e3%81%ae%e5%ae%9d%e5%ba%ab')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3270051-840x630.jpg
2026-03-26|アオウミガメ、メガネモチノウオ、ハナミノカサゴ|KUR||{PN}|{pn('%e9%80%8f%e8%a6%96%e5%ba%a640%ef%bd%8d%e3%81%ae%e4%b8%96%e7%95%8c%e3%81%a7')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/DJI_20260326102536_0021_D-840x630.jpg
2026-03-26|アカマツカサ、ハナゴンベ、ナデシコカクレエビ|KUR||{PN}|{pn('%e9%80%8f%e8%a6%96%e5%ba%a640%ef%bd%8d%e3%81%ae%e4%b8%96%e7%95%8c%e3%81%a7')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3260043-473x630.jpg
2026-03-26|ノコギリダイ、マンタ、ロウニンアジ|PNR||{PN}|{pn('%e9%80%8f%e8%a6%96%e5%ba%a640%ef%bd%8d%e3%81%ae%e4%b8%96%e7%95%8c%e3%81%a7')}|新城島ビッグコーナー（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3260090-840x630.jpg
2026-03-24|マンタ|ISG_W|manta|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e8%88%9e%e3%81%86')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/DJI_20260324130213_0006_D-840x630.jpg
2026-03-23|スカシテンジクダイ、カクレクマノミ、ツバメウオ|KUR||{PN}|{pn('%e3%82%a8%e3%82%ad%e3%82%b8%e3%83%83%e3%83%88%e5%af%b8%e5%89%8d%e3%81%a7%ef%bc%81')}|黒島テラピー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3230014-840x630.jpg
2026-03-23|ハナゴイ|KUR||{PN}|{pn('%e3%82%a8%e3%82%ad%e3%82%b8%e3%83%83%e3%83%88%e5%af%b8%e5%89%8d%e3%81%a7%ef%bc%81')}|黒島カメパラ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3230035-840x630.jpg
2026-03-23|ノコギリダイ、オオアカホシサンゴガニ|PNR||{PN}|{pn('%e3%82%a8%e3%82%ad%e3%82%b8%e3%83%83%e3%83%88%e5%af%b8%e5%89%8d%e3%81%a7%ef%bc%81')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3230001-840x630.jpg
2026-03-22|セジロクマノミ、ホソエダナガレハナサンゴ、ナデシコカクレエビ|KOH||{PN}|{pn('%e6%93%ac%e6%85%8b%e3%81%ae%e9%81%94%e4%ba%ba%e3%81%9f%e3%81%a1')}|カヤマ北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3220053-840x630.jpg
2026-03-22|ハタタテハゼ|ISG_N||{PN}|{pn('%e6%93%ac%e6%85%8b%e3%81%ae%e9%81%94%e4%ba%ba%e3%81%9f%e3%81%a1')}|野原ケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3220066-473x630.jpg
2026-03-21|アオウミガメ、ハナゴイ|ISG_W|ogamizaki|{PN}|{pn('%e9%80%a3%e4%bc%91%e5%88%9d%e3%83%9e%e3%83%b3%e3%82%bf%e3%83%bc%ef%bc%81')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3210007-840x630.jpg
2026-03-21|マンタ|ISG_W|manta|{PN}|{pn('%e9%80%a3%e4%bc%91%e5%88%9d%e3%83%9e%e3%83%b3%e3%82%bf%e3%83%bc%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3210054-840x630.jpg
2026-03-21|リュウキュウイソバナ、クダゴンベ、クマノミ、スザクサラサエビ|TAK||{PN}|{pn('%e9%80%a3%e4%bc%91%e5%88%9d%e3%83%9e%e3%83%b3%e3%82%bf%e3%83%bc%ef%bc%81')}|竹富島ミドルブック/トンガリの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3210090-840x630.jpg
2026-03-20|アオウミガメ、タイマイ、クマノミ、オトヒメエビ、マダラエイ|KUR||{PN}|{pn('%e6%98%a5%e5%88%86%e3%81%ae%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4%ef%bc%81')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3200014-840x630.jpg
2026-03-20|アカマツカサ|KUR||{PN}|{pn('%e6%98%a5%e5%88%86%e3%81%ae%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4%ef%bc%81')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3200038-473x630.jpg
2026-03-20|オジサン、クマノミ|ISG_E||{PN}|{pn('%e6%98%a5%e5%88%86%e3%81%ae%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4%ef%bc%81')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3200048-840x630.jpg
2026-03-19|キンメモドキ、アカククリ、ノコギリダイ、アマミスズメダイ、カクレクマノミ|ISG_W|osaki|{PN}|{pn('%e2%99%a1%e3%81%ae%e3%82%a2%e3%83%bc%e3%83%81%e3%81%a7')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3190011-840x630.jpg
2026-03-19|アオウミガメ|ISG_W|ogamizaki|{PN}|{pn('%e2%99%a1%e3%81%ae%e3%82%a2%e3%83%bc%e3%83%81%e3%81%a7')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3190054-840x630.jpg
2026-03-19|イシガキカエルウオ|ISG_W|manta|{PN}|{pn('%e2%99%a1%e3%81%ae%e3%82%a2%e3%83%bc%e3%83%81%e3%81%a7')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3190065-840x630.jpg
2026-03-18|マンタ、アオウミガメ、クマノミ|ISG_W|manta|{PN}|{pn('%e7%b4%a0%e9%80%9a%e3%82%8a%e3%81%a7%e3%82%82%e6%84%9f%e5%8b%95')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3180019-840x630.jpg
2026-03-16|アカネハナゴイ、ハナゴイ、キンギョハナダイ、エンマゴチ、アオウミガメ、スミレナガハナダイ、コブシメ|ISG_W|osaki|{PN}|{pn('%e3%82%81%e3%81%a3%e3%81%a1%e3%82%83%e7%b6%ba%e9%ba%97%e3%81%aa%e6%b5%b7%e2%98%86%e5%bd%a1')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3160050-840x630.jpg
2026-03-15|アオウミガメ、ルリスズメダイ、コブシメ|KUR||{PN}|{pn('%e6%98%a5%e3%81%ae%e3%83%91%e3%83%8a%e3%83%9e%e3%83%b3')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3150008-840x630.jpg
2026-03-15|マンタ|KUR||{PN}|{pn('%e6%98%a5%e3%81%ae%e3%83%91%e3%83%8a%e3%83%9e%e3%83%b3')}|黒島V2|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3150036-840x630.jpg
2026-03-15|マンタ|PNR||{PN}|{pn('%e6%98%a5%e3%81%ae%e3%83%91%e3%83%8a%e3%83%9e%e3%83%b3')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3150060-840x630.jpg
2026-03-14|ゴシキエビ、コクテンフグ、クマノミ、イソギンチャクエビ|ISG_E||{PN}|{pn('%e8%89%b2%e3%82%93%e3%81%aa%e7%94%9f%e7%89%a9%e3%81%a8')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3140019-840x630.jpg
2026-03-12|イシガキカエルウオ、ゴシキエビ、ネッタイミノカサゴ|ISG_W|nagurabay|{PN}|{pn('%e6%a5%b5%e4%b8%8a%e3%82%b5%e3%83%b3%e3%82%b4%ef%bc%86%e3%82%b9%e3%82%ba%e3%83%a1%e3%83%80%e3%82%a4%e3%81%9f%e3%81%a1')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3120027-840x630.jpg
2026-03-11|マンタ、アオウミガメ、モンツキカエルウオ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%83%96%e3%83%ab%e3%83%bc%e3%81%a8%e3%83%8a%e3%83%b3%e3%83%a8%e3%82%a6%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3110037-840x630.jpg
2026-03-10|オジサン、ヒナギンポ、アオギハゼ、ハタタテハゼ、クマノミ|ISG_E||{PN}|{pn('%e5%a9%9a%e5%a7%bb%e8%89%b2%e3%83%90%e3%83%aa%e3%83%90%e3%83%aa%e3%81%ae')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3100005-840x630.jpg
2026-03-09|コモンシコロサンゴ、ヨスジフエダイ、ノコギリダイ、デバスズメダイ|TAK||{PN}|{pn('%e8%a6%8b%e4%b8%8a%e3%81%92%e3%82%8b%e9%a0%ad%e4%b8%8a%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf')}|竹富島ジャガイモの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3090001-840x630.jpg
2026-03-09|アオウミガメ、ナンヨウハギ、マンタ|KUR||{PN}|{pn('%e8%a6%8b%e4%b8%8a%e3%81%92%e3%82%8b%e9%a0%ad%e4%b8%8a%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3090024-840x630.jpg
2026-03-09|カスミチョウチョウウオ、アカマツカサ|KUR||{PN}|{pn('%e8%a6%8b%e4%b8%8a%e3%81%92%e3%82%8b%e9%a0%ad%e4%b8%8a%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3090039-840x630.jpg
2026-03-08|マンタ|KUR||{PN}|{pn('%e8%88%88%e5%a5%aemax%e3%83%9e%e3%83%b3%e3%82%bf%e7%a5%ad%e3%82%8a')}|黒島N|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3080013-840x630.jpg
2026-03-07|クマノミ、コクテンフグ、ハマクマノミ|ISG_E||{PN}|{pn('%e3%81%98%e3%81%a3%e3%81%8f%e3%82%8a%e6%b0%b4%e4%b8%ad%e7%94%9f%e7%89%a9%e6%8e%a2%e7%b4%a2')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3070006-840x630.jpg
2026-03-07|ハナミノカサゴ、セジロクマノミ|ISG_E||{PN}|{pn('%e3%81%98%e3%81%a3%e3%81%8f%e3%82%8a%e6%b0%b4%e4%b8%ad%e7%94%9f%e7%89%a9%e6%8e%a2%e7%b4%a2')}|桜口インリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3070054-840x630.jpg
2026-03-02|トゲチョウチョウウオ、ネッタイスズメダイ、シマキンチャクフグ、イシガキカエルウオ、ミナミギンポ、スカシテンジクダイ|KUR||{PN}|{pn('%e3%82%86%e3%82%8b%e3%82%8a%e3%81%a8%e7%a0%82%e5%9c%b0%e3%81%a7')}|黒島オアシス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/03/P3020019-653x630.jpg
2026-02-25|アオウミガメ、ハナゴンベ、ホソエダナガレハナサンゴ、ナデシコカクレエビ、モンツキカエルウオ|KUR||{PN}|{pn('%e3%83%a9%e3%83%96%e3%83%a9%e3%83%96%e3%83%94%e3%82%ab%e3%83%81%e3%83%a5%e3%83%bc%e2%99%a1')}|黒島タートルリーフ/V字ドロップ（浅場）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2250023-473x630.jpg
2026-02-25|ツノダシ、アオギハゼ、オジサン、センジュイソギンチャク、カクレクマノミ、クマノミ|ISG_E||{PN}|{pn('%e3%83%a9%e3%83%96%e3%83%a9%e3%83%96%e3%83%94%e3%82%ab%e3%83%81%e3%83%a5%e3%83%bc%e2%99%a1')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2250109-840x630.jpg
2026-02-24|ピグミーシーホース、ヘラジカハナヤサイサンゴ、カスリフサカサゴ|KOH||{PN}|{pn('%e3%83%94%e3%83%b3%e3%82%af%e3%81%ae%e3%82%a6%e3%83%9f%e3%82%a6%e3%83%81%e3%83%af%e3%81%ab%e3%81%af%ef%bc%81')}|小浜島ノースパラダイス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2240027-840x630.jpg
2026-02-24|デバスズメダイ、ヒトヅラハリセンボン、ホシテンス|KOH||{PN}|{pn('%e3%83%94%e3%83%b3%e3%82%af%e3%81%ae%e3%82%a6%e3%83%9f%e3%82%a6%e3%83%81%e3%83%af%e3%81%ab%e3%81%af%ef%bc%81')}|カヤマ島ソルトフィールド|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2240051-840x630.jpg
2026-02-23|ヨコシマクロダイ、テングハギ、マンタ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e6%b0%b4%e9%9d%a2%e3%83%9e%e3%83%b3%e3%82%bf%e3%82%b7%e3%83%a7%e3%83%bc')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2230011-840x630.jpg
2026-02-22|クマノミ、タイマイ|ISG_W|ogamizaki|{PN}|{pn('%e3%81%8a%e4%b9%85%e3%81%97%e3%81%b6%e3%82%8a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e9%99%8d%e8%87%a8')}|御神崎タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2220002-473x630.jpg
2026-02-22|マンタ、ハマクマノミ|ISG_W|manta|{PN}|{pn('%e3%81%8a%e4%b9%85%e3%81%97%e3%81%b6%e3%82%8a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e9%99%8d%e8%87%a8')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2220037-840x630.jpg
2026-02-21|アケボノハゼ、ヒレボシミノカサゴ、キンギョハナダイ、アカネハナゴイ|ISG_W|osaki|{PN}|{pn('%e3%83%ac%e3%82%a2%e3%81%aa%e3%83%8f%e3%82%bc%e3%81%9f%e3%81%a1')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2210012-840x630.jpg
2026-02-21|テングカワハギ|TAK||{PN}|{pn('%e3%83%ac%e3%82%a2%e3%81%aa%e3%83%8f%e3%82%bc%e3%81%9f%e3%81%a1')}|竹富島海底温泉|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2210089-840x630.jpg
2026-02-21|ハナゴイ、ヘラジカハナヤサイサンゴ、カサイダルマハゼ、クマノミ|ISG_W|manta|{PN}|{pn('%e3%83%ac%e3%82%a2%e3%81%aa%e3%83%8f%e3%82%bc%e3%81%9f%e3%81%a1')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2210058-840x630.jpg
2026-02-19|ミナミハタンポ、アカマツカサ、タイマイ|KUR||{PN}|{pn('%e8%a8%80%e8%91%89%e3%82%92%e5%a4%b1%e3%81%86%e3%81%bb%e3%81%a9%e3%81%ae%e9%9d%92%ef%bc%81')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2190011-840x630.jpg
2026-02-19|マンタ|PNR||{PN}|{pn('%e8%a8%80%e8%91%89%e3%82%92%e5%a4%b1%e3%81%86%e3%81%bb%e3%81%a9%e3%81%ae%e9%9d%92%ef%bc%81')}|新城島ビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/GOPR1874-1-720x630.jpg
2026-02-18|クマノミ、カクレクマノミ、センジュイソギンチャク、コクテンフグ、オジサン|ISG_E||{PN}|{pn('%e3%82%ad%e3%83%a9%e3%82%ad%e3%83%a9%e3%81%aa%e7%9b%ae%e3%81%8c%e3%81%84%e3%81%a3%e3%81%b1%e3%81%84%ef%bc%81')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2180014-840x630.jpg
2026-02-16|アケボノハゼ、ナデシコカクレエビ、ホソエダナガレハナサンゴ|KUR||{PN}|{pn('%e3%82%b0%e3%83%a9%e3%83%87%e3%83%bc%e3%82%b7%e3%83%a7%e3%83%b3%e3%81%8c%e5%8f%8d%e5%89%87%e7%9a%84%e3%81%aa%e7%be%8e%e3%81%97%e3%81%95')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2160010-840x630.jpg
2026-02-16|クダゴンベ、リュウキュウイソバナ|TAK||{PN}|{pn('%e3%82%b0%e3%83%a9%e3%83%87%e3%83%bc%e3%82%b7%e3%83%a7%e3%83%b3%e3%81%8c%e5%8f%8d%e5%89%87%e7%9a%84%e3%81%aa%e7%be%8e%e3%81%97%e3%81%95')}|竹富島フォレストヒル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/GOPR1844-737x630.jpg
2026-02-15|バラクーダ、アオウミガメ、アケボノハゼ、クマノミ|ISG_W|yarabuzaki|{PN}|{pn('%e5%9c%a7%e5%b7%bb%e3%81%ae%e3%83%90%e3%83%a9%e3%82%af%e3%83%bc%e3%83%80')}|屋良部崎豆腐岩|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/DJI_20260215090901_0008_D-840x630.jpg
2026-02-15|シマキンチャクフグ、ハマサンゴ、ネムリブカ、グルクン|ISG_W|nagurabay|{PN}|{pn('%e5%9c%a7%e5%b7%bb%e3%81%ae%e3%83%90%e3%83%a9%e3%82%af%e3%83%bc%e3%83%80')}|名蔵湾コーラルガーデン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2150176-840x630.jpg
2026-02-14|アカククリ、ゴシキエビ|ISG_W|nagurabay|{PN}|{pn('%e7%be%bd%e3%81%b0%e3%81%9f%e3%81%8f%e3%83%80%e3%82%a4%e3%83%90%e3%83%bc')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2140014-840x630.jpg
2026-02-13|アオウミガメ、コクテンフグ、グルクン、タカサゴ、チンアナゴ、カクレクマノミ|ISG_W|osaki|{PN}|{pn('%e5%a4%a7%e5%b4%8e%e3%81%a7%e6%b0%b4%e9%9d%a2%e3%83%9e%e3%83%b3%e3%82%bf')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2130004-840x630.jpg
2026-02-12|メガネゴンベ、ヨコシマクロダイ|KUR||{PN}|{pn('%e3%83%81%e3%83%a9%e8%a6%8b%e3%81%a7%e3%82%82%e6%84%9f%e5%8b%95')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2120003-840x630.jpg
2026-02-11|グルクン、マンタ、アオウミガメ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%81%ae%e3%83%96%e3%83%ab%e3%83%bc%e3%81%ae%e4%b8%96%e7%95%8c%e3%81%b8')}|黒島カメパラ（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2110001-840x630.jpg
2026-02-09|タイマイ、アオウミガメ、マンタ|KUR||{PN}|{pn('%e5%a4%a7%e8%88%88%e5%a5%ae%e3%81%ae%e9%bb%92%e5%b3%b6%e3%83%b3%e3%82%bf%ef%bc%81')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2090001-840x630.jpg
2026-02-06|アオウミガメ、ハナビラクマノミ、チンアナゴ|ISG_W|osaki|{PN}|{pn('%e8%83%b8%e9%b0%ad%e3%82%92%e7%be%bd%e3%81%b0%e3%81%9f%e3%81%8b%e3%81%9b%e3%81%a6%e9%80%b2%e3%82%80%e9%a3%9b%e7%bf%94%e3%83%9e%e3%83%b3%e3%82%bf')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2060012-840x630.jpg
2026-02-06|マンタ、コバンザメ|ISG_W|manta|{PN}|{pn('%e8%83%b8%e9%b0%ad%e3%82%92%e7%be%bd%e3%81%b0%e3%81%9f%e3%81%8b%e3%81%9b%e3%81%a6%e9%80%b2%e3%82%80%e9%a3%9b%e7%bf%94%e3%83%9e%e3%83%b3%e3%82%bf')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2060065-840x630.jpg
2026-02-06|スカシテンジクダイ、カシワハナダイ、クマノミ|TAK||{PN}|{pn('%e8%83%b8%e9%b0%ad%e3%82%92%e7%be%bd%e3%81%b0%e3%81%9f%e3%81%8b%e3%81%9b%e3%81%a6%e9%80%b2%e3%82%80%e9%a3%9b%e7%bf%94%e3%83%9e%e3%83%b3%e3%82%bf')}|竹富島ミドルブック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2060102-840x630.jpg
2026-02-05|アオヤガラ、ロクセンスズメダイ|ISG_W|nagurabay|{PN}|{pn('%e4%bb%8a%e6%97%a5%e5%87%ba%e4%bc%9a%e3%81%a3%e3%81%9f%e6%84%9b%e3%81%99%e3%81%b9%e3%81%8d%e9%9a%a3%e4%ba%ba%e3%81%9f%e3%81%a1')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2050001-840x630.jpg
2026-02-05|ロウニンアジ|ISG_W|ogamizaki|{PN}|{pn('%e4%bb%8a%e6%97%a5%e5%87%ba%e4%bc%9a%e3%81%a3%e3%81%9f%e6%84%9b%e3%81%99%e3%81%b9%e3%81%8d%e9%9a%a3%e4%ba%ba%e3%81%9f%e3%81%a1')}|御神崎灯台下南|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2050027-840x630.jpg
2026-02-05|イシガキカエルウオ|ISG_W|manta|{PN}|{pn('%e4%bb%8a%e6%97%a5%e5%87%ba%e4%bc%9a%e3%81%a3%e3%81%9f%e6%84%9b%e3%81%99%e3%81%b9%e3%81%8d%e9%9a%a3%e4%ba%ba%e3%81%9f%e3%81%a1')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/02/P2050046-840x630.jpg
2026-01-27|アケボノハゼ、ハナゴンベ|KUR||{PN}|{pn('%e3%82%be%e3%83%ad%e7%9b%ae%e3%83%80%e3%82%a4%e3%83%96%e3%81%af%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%a7%e3%81%8a%e7%a5%9d%e3%81%84')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/01/P1270005r-899x630.jpg
2026-01-27|アカククリ、カミソリウオ|KUR||{PN}|{pn('%e3%82%be%e3%83%ad%e7%9b%ae%e3%83%80%e3%82%a4%e3%83%96%e3%81%af%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%a7%e3%81%8a%e7%a5%9d%e3%81%84')}|黒島仲本ケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/01/P1270072-473x630.jpg
2026-01-26|ツムブリ、イシガキカエルウオ|KOH||{PN}|{pn('%e5%b9%b2%e6%94%af%e3%81%af%e7%a2%ba%e3%81%8b%e3%83%bb%e3%83%bb%e3%83%bb%e3%82%b7%e3%83%bc%e3%83%9b%e3%83%bc%e3%82%b9')}|小浜島テーパラ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/01/P1260034-840x630.jpg
2026-01-26|シマキンチャクフグ|KOH||{PN}|{pn('%e5%b9%b2%e6%94%af%e3%81%af%e7%a2%ba%e3%81%8b%e3%83%bb%e3%83%bb%e3%83%bb%e3%82%b7%e3%83%bc%e3%83%9b%e3%83%bc%e3%82%b9')}|浜島東の東|https://www.painushima-divesite.com/system/wp-content/uploads/2026/01/P1260051-840x630.jpg
2026-01-23|コモンシコロサンゴ、デバスズメダイ、グルクン、ノコギリダイ、ヨスジフエダイ|TAK||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%83%b3%e3%82%bf%e7%b5%b6%e5%a5%bd%e8%aa%bf')}|竹富島ジャガイモの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/01/P1230009-840x630.jpg
2026-01-23|アオウミガメ、ハタタテハゼ、クマノミ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%83%b3%e3%82%bf%e7%b5%b6%e5%a5%bd%e8%aa%bf')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/01/P1230012-840x630.jpg
2026-01-23|ハナゴンベ、マンタ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%83%b3%e3%82%bf%e7%b5%b6%e5%a5%bd%e8%aa%bf')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/01/P1230077-840x630.jpg
2026-05-18|ハマクマノミ|ISG_W|manta|{PN}|{pn('%e7%9c%9f%e5%a4%8f%e6%97%a5%e7%9b%ae%e5%89%8d%e3%81%ae%e7%9f%b3%e5%9e%a3%e5%b3%b6')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5180002-840x630.jpg
2026-05-18|ネムリブカ、クマノミ、マンタ、ハナゴイ|ISG_W|manta|{PN}|{pn('%e7%9c%9f%e5%a4%8f%e6%97%a5%e7%9b%ae%e5%89%8d%e3%81%ae%e7%9f%b3%e5%9e%a3%e5%b3%b6')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5180005-840x630.jpg
2026-05-19|コブシメ、カクレクマノミ、クマノミ、ハダカハオコゼ|ISG_W|osaki|{PN}|{pn('%e9%80%8f%e3%81%8d%e9%80%9a%e3%82%8b%e6%b0%b4%e3%81%ae%e4%b8%ad%e3%81%b8')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5190020-840x630.jpg
2026-05-19|チョウチョウウオ、イシガキカエルウオ|ISG_W|nagurabay|{PN}|{pn('%e9%80%8f%e3%81%8d%e9%80%9a%e3%82%8b%e6%b0%b4%e3%81%ae%e4%b8%ad%e3%81%b8')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/DJI_20260519112008_0009_D-840x630.jpg
2026-05-20|デバスズメダイ|TAK||{PN}|{pn('%e7%9c%9f%e5%a4%8f%e6%97%a5%e7%9b%ae%e5%89%8d')}|竹富島ポッキー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/IMG_2916-840x630.jpeg
2026-05-20|アオウミガメ、ハマクマノミ|ISG_W|manta|{PN}|{pn('%e7%9c%9f%e5%a4%8f%e6%97%a5%e7%9b%ae%e5%89%8d')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5200008-840x630.jpg
2026-05-21|アオウミガメ、センジュイソギンチャク、カクレクマノミ|ISG_W|ogamizaki|{PN}|{pn('%e7%9c%9f%e5%a4%8f%e6%97%a5%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf%e6%97%a5')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5210019-473x630.jpg
2026-05-21|マンタ|ISG_W|manta|{PN}|{pn('%e7%9c%9f%e5%a4%8f%e6%97%a5%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf%e6%97%a5')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5210057-840x630.jpg
2026-05-22|コモンシコロサンゴ、ヨスジフエダイ、デバスズメダイ、ニセゴイシウツボ|TAK||{PN}|{pn('%e3%83%89%e8%bf%ab%e5%8a%9b%e3%81%aa%e3%83%9e%e3%82%b0%e3%83%ad')}|竹富島ジャガイモ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5220019-840x630.jpg
2026-05-22|イソマグロ、ギンガメアジ、バラクーダ|TAK||{PN}|{pn('%e3%83%89%e8%bf%ab%e5%8a%9b%e3%81%aa%e3%83%9e%e3%82%b0%e3%83%ad')}|竹富島トカキン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5220031-840x630.jpg
2026-05-22|ナガレハナサンゴ|TAK||{PN}|{pn('%e3%83%89%e8%bf%ab%e5%8a%9b%e3%81%aa%e3%83%9e%e3%82%b0%e3%83%ad')}|竹富島パヤオ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5220084-840x630.jpg
2026-05-22|テングカワハギ、アヤコショウダイ|TAK||{PN}|{pn('%e3%83%89%e8%bf%ab%e5%8a%9b%e3%81%aa%e3%83%9e%e3%82%b0%e3%83%ad')}|竹富島海底温泉|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5220103-840x630.jpg
2026-05-23|ゴシキエビ、コモンシコロサンゴ、クロスジスカシテンジクダイ|ISG_W|nagurabay|{PN}|{pn('%e3%81%a9%e3%81%a1%e3%82%89%e3%81%8b%e3%81%8c%e6%93%ac%e6%85%8b%ef%bc%9f%ef%bc%81')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5230016-840x630.jpg
2026-05-23|テングカワハギ、マンタ|ISG_W|manta|{PN}|{pn('%e3%81%a9%e3%81%a1%e3%82%89%e3%81%8b%e3%81%8c%e6%93%ac%e6%85%8b%ef%bc%9f%ef%bc%81')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5230026-840x630.jpg
2026-05-23|アオウミガメ、メガネモチノウオ|ISG_W|manta|{PN}|{pn('%e3%81%a9%e3%81%a1%e3%82%89%e3%81%8b%e3%81%8c%e6%93%ac%e6%85%8b%ef%bc%9f%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5230058-840x630.jpg
2026-05-24|ピグミーシーホース|KOH||{PN}|{pn('%e7%9f%b3%e8%a5%bf%e7%a4%81%e6%b9%96%e3%81%ae%e7%94%9f%e3%81%8d%e7%89%a9%e3%81%9f%e3%81%a1')}|小浜島パラダイス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5240047-840x630.jpg
2026-05-24|グルクン、イシガキカエルウオ|ISG_N||{PN}|{pn('%e7%9f%b3%e8%a5%bf%e7%a4%81%e6%b9%96%e3%81%ae%e7%94%9f%e3%81%8d%e7%89%a9%e3%81%9f%e3%81%a1')}|野原ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5240074-840x630.jpg
2026-05-24|センジュイソギンチャク、カクレクマノミ、ナガレハナサンゴ|KOH||{PN}|{pn('%e7%9f%b3%e8%a5%bf%e7%a4%81%e6%b9%96%e3%81%ae%e7%94%9f%e3%81%8d%e7%89%a9%e3%81%9f%e3%81%a1')}|カヤマ北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5240031-840x630.jpg
2026-05-25|コブシメ|TAK||{PN}|{pn('%e8%b2%ab%e7%a6%84%e3%81%ae%e3%81%82%e3%82%8b%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5250021-473x630.jpg
2026-05-25|ネッタイミノカサゴ、ウミガメ|ISG_W|ogamizaki|{PN}|{pn('%e8%b2%ab%e7%a6%84%e3%81%ae%e3%81%82%e3%82%8b%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1')}|御神崎タートルキッス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5250065-840x630.jpg
2026-05-25|キンメモドキ、スカシテンジクダイ|ISG_W|sakieda|{PN}|{pn('%e8%b2%ab%e7%a6%84%e3%81%ae%e3%81%82%e3%82%8b%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1')}|崎枝ビッグアーチ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5250085-840x630.jpg
2026-05-28|コモンシコロサンゴ、テングカワハギ|TAK||{PN}|{pn('%e7%b5%82%e7%9b%a4%e3%81%ae%e5%93%80%e6%84%81%e6%bc%82%e3%81%86%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1%e3%81%ae%e2%99%82')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5280006-840x630.jpg
2026-05-28|コブシメ、ハダカハオコゼ|ISG_W|osaki|{PN}|{pn('%e7%b5%82%e7%9b%a4%e3%81%ae%e5%93%80%e6%84%81%e6%bc%82%e3%81%86%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1%e3%81%ae%e2%99%82')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5280108-840x630.jpg
2026-05-28|アカククリ、ツバメウオ|ISG_W|osaki|{PN}|{pn('%e7%b5%82%e7%9b%a4%e3%81%ae%e5%93%80%e6%84%81%e6%bc%82%e3%81%86%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1%e3%81%ae%e2%99%82')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5280141-840x630.jpg
2026-05-29|リュウキュウイソバナ、クダゴンベ、ウミウシカクレエビ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%b3%b6%e3%81%ab')}|竹富島ミドルブック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5290031-840x630.jpg
2026-05-29|スカシテンジクダイ、ケラマハナダイ、キンギョハナダイ、ヤシャハゼ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%b3%b6%e3%81%ab')}|竹富島トンガリの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5290064-840x630.jpg
2026-05-29|イソマグロ、バラクーダ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%b3%b6%e3%81%ab')}|竹富島トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5290085-840x630.jpg
2026-05-30|ハダカハオコゼ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a8%e3%81%ae%e5%89%8d%e3%81%ab')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5300005-840x630.jpg
2026-05-30|アオウミガメ、コブシメ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a8%e3%81%ae%e5%89%8d%e3%81%ab')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5300086-840x630.jpg
2026-05-30|アカネハナゴイ、キンギョハナダイ、ヤッコエイ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a8%e3%81%ae%e5%89%8d%e3%81%ab')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/05/P5300045-840x630.jpg
2026-06-02|アオウミガメ、グルクン|ISG_E|miyarabay|{PN}|{pn('%e5%8f%b0%e9%a2%a8%e6%98%8e%e3%81%916%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88')}|宮良湾ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6020005-840x630.jpg
2026-06-02|セジロクマノミ、ハマクマノミ、オオアカホシサンゴガニ、アオウミガメ|ISG_E|miyarabay|{PN}|{pn('%e5%8f%b0%e9%a2%a8%e6%98%8e%e3%81%916%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6020019-840x630.jpg
2026-06-03|ユビエダハマサンゴ、ハナゴイ、キンギョハナダイ、アカネハナゴイ、ユカタハタ、ハダカハオコゼ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%82%af%e3%83%aa%e3%83%bc%e3%83%8b%e3%83%b3%e3%82%b0%e3%81%a7%e6%b0%97%e6%8c%81%e3%81%a1%e8%89%af%e3%81%95%e3%81%9d%e3%81%86')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6030030-840x630.jpg
2026-06-03|ギンガハゼ、ヤシャハゼ|TAK||{PN}|{pn('%e3%82%af%e3%83%aa%e3%83%bc%e3%83%8b%e3%83%b3%e3%82%b0%e3%81%a7%e6%b0%97%e6%8c%81%e3%81%a1%e8%89%af%e3%81%95%e3%81%9d%e3%81%86')}|竹富島トンガリの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6030051-840x630.jpg
2026-06-04|ミドリイシ、デバスズメダイ、コモンシコロサンゴ、クロオビアトヒキテンジクダイ、コブシメ|TAK||{PN}|{pn('%e3%81%be%e3%81%a0%e6%b1%82%e6%84%9b%e3%81%97%e3%81%a6%e3%81%be%e3%81%97%e3%81%9f%e2%99%a1')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6040065-840x630.jpg
2026-06-04|アカククリ、ハタタテダイ|TAK||{PN}|{pn('%e3%81%be%e3%81%a0%e6%b1%82%e6%84%9b%e3%81%97%e3%81%a6%e3%81%be%e3%81%97%e3%81%9f%e2%99%a1')}|竹富島漁礁|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6040125-840x630.jpg
2026-06-05|ツバメウオ、アカククリ|ISG_W|osaki|{PN}|{pn('%e6%84%8f%e5%a4%96%e3%81%a8%e6%99%b4%e3%82%8c%e3%81%9f')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6050023-840x630.jpg
2026-06-05|クマノミ、カクレクマノミ、モンツキカエルウオ|ISG_W|ogamizaki|{PN}|{pn('%e6%84%8f%e5%a4%96%e3%81%a8%e6%99%b4%e3%82%8c%e3%81%9f')}|御神崎灯台北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6050054-840x630.jpg
2026-06-06|デバスズメダイ、コモンシコロサンゴ、クロオビアトヒキテンジクダイ、コブシメ|TAK||{PN}|{pn('%e7%86%b1%e5%b8%af%e4%bd%8e%e6%b0%97%e5%9c%a7%e3%81%ae')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6060086-840x630.jpg
2026-06-06|ハタタテハゼ、ミナミハタンポ|KOH||{PN}|{pn('%e7%86%b1%e5%b8%af%e4%bd%8e%e6%b0%97%e5%9c%a7%e3%81%ae')}|ドルフィンケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6060014-840x630.jpg
2026-06-06|ナガレハナサンゴ、ナデシコカクレエビ、セジロクマノミ|KOH||{PN}|{pn('%e7%86%b1%e5%b8%af%e4%bd%8e%e6%b0%97%e5%9c%a7%e3%81%ae')}|カヤマ北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6060035-840x630.jpg
2026-06-09|アカマツカサ、ツバメタナバタウオ、アオギハゼ|ISG_W|sakieda|{PN}|{pn('%e3%82%b0%e3%83%ab%e3%82%af%e3%83%b3%e3%81%ae%e7%be%a4%e3%82%8c')}|崎枝ビッグアーチ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6090005-473x630.jpg
2026-06-10|テングカワハギ、カクレクマノミ、ウスモモテンジクダイ、クロスジスカシテンジクダイ、アオウミガメ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%b3%b6%e3%81%ae%e5%8c%97')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260610105108_0007_D-840x630.jpg
2026-06-10|ハナミノカサゴ、ワモンダコ、アカククリ、ハタタテダイ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%b3%b6%e3%81%ae%e5%8c%97')}|竹富島漁礁|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6100033-840x630.jpg
2026-06-11|ユビエダハマサンゴ、デバスズメダイ、コモンシコロサンゴ、スカシテンジクダイ、クマノミ、セジロクマノミ、ヨスジフエダイ、キンギョハナダイ、アカネハナゴイ、ロクセンスズメダイ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%b3%b6%e3%81%ae%e5%8d%97%e3%82%a8%e3%83%aa%e3%82%a2')}|竹富島ジャガイモ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260611142716_0003_D-840x630.jpg
2026-06-11|ギンガメアジ、イソマグロ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e5%b3%b6%e3%81%ae%e5%8d%97%e3%82%a8%e3%83%aa%e3%82%a2')}|竹富島トカキン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6110017-840x630.jpg
2026-06-12|ハナミノカサゴ、ウスモモテンジクダイ、スカシテンジクダイ、ネオンテンジクダイ|ISG_W|nagurabay|{PN}|{pn('%ef%bc%93%e7%a8%ae%e3%81%ae%e3%83%84%e3%83%90%e3%83%a1%e3%82%a6%e3%82%aa')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6120011-840x630.jpg
2026-06-12|アカククリ、ツバメウオ、ミカヅキツバメウオ、ハナヒゲウツボ、ウミウシカクレエビ、オトヒメエビ|ISG_W|osaki|{PN}|{pn('%ef%bc%93%e7%a8%ae%e3%81%ae%e3%83%84%e3%83%90%e3%83%a1%e3%82%a6%e3%82%aa')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260612104225_0021_D-840x630.jpg
2026-06-12|アオウミガメ、ネッタイミノカサゴ、コブシメ、ハダカハオコゼ|ISG_W|osaki|{PN}|{pn('%ef%bc%93%e7%a8%ae%e3%81%ae%e3%83%84%e3%83%90%e3%83%a1%e3%82%a6%e3%82%aa')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6120065-840x630.jpg
2026-06-13|アカネハナゴイ、キンギョハナダイ、ハナゴイ、ヤッコエイ|ISG_W|osaki|{PN}|{pn('%ef%bc%96%e6%9c%88%e5%88%9d%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%9f%ef%bc%81')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260613091557_0003_D-840x630.jpg
2026-06-13|マンタ|ISG_W|manta|{PN}|{pn('%ef%bc%96%e6%9c%88%e5%88%9d%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%9f%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6130036-840x630.jpg
2026-06-13|キンメモドキ、スカシテンジクダイ、ハナミノカサゴ|ISG_W|yarabuzaki|{PN}|{pn('%ef%bc%96%e6%9c%88%e5%88%9d%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%9f%ef%bc%81')}|屋良部崎コーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260613132436_0013_D-840x630.jpg
2026-06-15|デバスズメダイ、コブシメ、ウスモモテンジクダイ、クロスジスカシテンジクダイ|TAK||{PN}|{pn('%e7%a6%81%e6%bc%81%e8%a7%a3%e7%a6%81%e3%83%9e%e3%82%b5%e3%83%bc%e3%82%b0%e3%83%81')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6150004-840x630.jpg
2026-06-16|デバスズメダイ、ハナミノカサゴ|TAK||{PN}|{pn('%e3%83%91%e3%83%a4%e3%82%aa%e3%81%ae%e3%83%95%e3%82%b0')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6160014-840x630.jpg
2026-06-16|ホンソメワケベラ|TAK||{PN}|{pn('%e3%83%91%e3%83%a4%e3%82%aa%e3%81%ae%e3%83%95%e3%82%b0')}|竹富島漁礁|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260616102443_0008_D-840x630.jpg
2026-06-17|カノコイセエビ、カスリフサカサゴ|ISG_W|ogamizaki|{PN}|{pn('%e8%b1%aa%e5%bf%ab%e3%81%aa%e3%83%96%e3%83%ac%e3%82%a4%e3%82%af%e3%81%99%e3%82%8b%e6%b3%a2')}|御神崎灯台下南|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260617092156_0012_D-840x630.jpg
2026-06-17|マンタ|ISG_W|manta|{PN}|{pn('%e8%b1%aa%e5%bf%ab%e3%81%aa%e3%83%96%e3%83%ac%e3%82%a4%e3%82%af%e3%81%99%e3%82%8b%e6%b3%a2')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6170053-840x630.jpg
2026-06-17|アカネハナゴイ、ハナゴイ、スミレナガハナダイ|ISG_W||{PN}|{pn('%e8%b1%aa%e5%bf%ab%e3%81%aa%e3%83%96%e3%83%ac%e3%82%a4%e3%82%af%e3%81%99%e3%82%8b%e6%b3%a2')}|底地沖グルクンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6170051-840x630.jpg
2026-06-18|アカククリ、ツバメウオ、ホンソメワケベラ、クマノミ、イソギンチャクエビ、ハダカハオコゼ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%83%84%e3%82%a2%e3%82%a8%e3%82%a4%e3%81%8b%e3%82%89%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e7%99%bb%e5%a0%b4')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260618093319_0005_D-473x630.jpg
2026-06-18|ツカエイ、マンタ|ISG_W|manta|{PN}|{pn('%e3%83%84%e3%82%a2%e3%82%a8%e3%82%a4%e3%81%8b%e3%82%89%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e7%99%bb%e5%a0%b4')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260618115346_0027_D-649x630.jpg
2026-06-19|リュウキュウキッカサンゴ、グルクン|KOH||{PN}|{pn('%e5%8b%9d%e6%89%8b%e3%81%ab%e6%a2%85%e9%9b%a8%e6%98%8e%e3%81%91%e5%ae%a3%e8%a8%80')}|小浜島オランダ口|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6190007-840x630.jpg
2026-06-19|ハナミノカサゴ|IRI||{PN}|{pn('%e5%8b%9d%e6%89%8b%e3%81%ab%e6%a2%85%e9%9b%a8%e6%98%8e%e3%81%91%e5%ae%a3%e8%a8%80')}|西表島野原ケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6190038-473x630.jpg
2026-06-19|ツバメウオ、ハマクマノミ|IRI||{PN}|{pn('%e5%8b%9d%e6%89%8b%e3%81%ab%e6%a2%85%e9%9b%a8%e6%98%8e%e3%81%91%e5%ae%a3%e8%a8%80')}|西表島野原ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6190053-840x630.jpg
2026-06-20|アオウミガメ、イシガキカエルウオ|ISG_W|ogamizaki|{PN}|{pn('%e5%85%89%e5%b7%ae%e3%81%97%e8%be%bc%e3%82%80%e5%9c%b0%e5%bd%a2%e3%81%aa%e3%81%a9')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6200011-473x630.jpg
2026-06-20|オニカサゴ、エンマゴチ、ヒナギンポ|ISG_W|ogamizaki|{PN}|{pn('%e5%85%89%e5%b7%ae%e3%81%97%e8%be%bc%e3%82%80%e5%9c%b0%e5%bd%a2%e3%81%aa%e3%81%a9')}|御神崎灯台南|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260620110023_0016_D-1119x630.jpg
2026-06-21|アカククリ、ハマサンゴ、メガネモチノウオ|ISG_W|osaki|{PN}|{pn('%e5%b0%8f%e9%ad%9a%e3%81%ab%e3%82%a2%e3%82%bf%e3%83%bc%e3%83%83%e3%82%af%ef%bc%81')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6210008-840x630.jpg
2026-06-21|アオウミガメ|ISG_W|ogamizaki|{PN}|{pn('%e5%b0%8f%e9%ad%9a%e3%81%ab%e3%82%a2%e3%82%bf%e3%83%bc%e3%83%83%e3%82%af%ef%bc%81')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6210088-840x630.jpg
2026-06-22|アカククリ、ヤシャハゼ、コトブキテッポウエビ、マダラタルミ|ISG_W|osaki|{PN}|{pn('%e3%83%92%e3%83%a9%e3%83%92%e3%83%a9%e8%88%9e%e3%81%86')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6220060-840x630.jpg
2026-06-22|アオウミガメ|ISG_W|manta|{PN}|{pn('%e3%83%92%e3%83%a9%e3%83%92%e3%83%a9%e8%88%9e%e3%81%86')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6220110-840x630.jpg
2026-06-23|ピグミーシーホース|KOH||{PN}|{pn('%e7%9f%b3%e8%a5%bf%e7%a4%81%e6%b9%96%e3%81%ae%e3%82%b5%e3%83%b3%e3%82%b4%e3%83%91%e3%83%a9%e3%82%b4%e3%82%a4%e3%82%b9%ef%bd%9e%ef%bc%81')}|小浜島パラダイス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260623131954_0025_D-840x630.jpg
2026-06-23|カシワハナダイ、ナンヨウハギ|KOH||{PN}|{pn('%e7%9f%b3%e8%a5%bf%e7%a4%81%e6%b9%96%e3%81%ae%e3%82%b5%e3%83%b3%e3%82%b4%e3%83%91%e3%83%a9%e3%82%b4%e3%82%a4%e3%82%b9%ef%bd%9e%ef%bc%81')}|浜島東|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260623090106_0004_D-840x630.jpg
2026-06-24|アオウミガメ、アカヒメジ、チンアナゴ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a8%ef%bc%97%e5%8f%b7%e5%89%8d%e3%81%ab')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6240002-840x630.jpg
2026-06-24|アカネハナゴイ、メガネモチノウオ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a8%ef%bc%97%e5%8f%b7%e5%89%8d%e3%81%ab')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6240015-840x630.jpg
2026-06-24|デバスズメダイ|ISG_W|nagurabay|{PN}|{pn('%e5%8f%b0%e9%a2%a8%ef%bc%97%e5%8f%b7%e5%89%8d%e3%81%ab')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260624125546_0029_D-840x630.jpg
2026-06-26|カクレクマノミ、ハマクマノミ、クマノミ|ISG_E||{PN}|{pn('%e5%8f%b0%e9%a2%a8%e6%98%8e%e3%81%91%e5%8d%88%e5%be%8c%e3%81%8b%e3%82%89%e5%87%ba%e8%88%aa%ef%bd%9e')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6260008-840x630.jpg
2026-06-27|ウミガメ、ハナヒゲウツボ、ヤッコエイ|ISG_W|osaki|{PN}|{pn('%e7%a0%82%e5%9c%b0%e3%81%ab%e8%ba%ab%e3%82%92%e9%9a%a0%e3%81%99')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6270030-473x630.jpg
2026-06-27|アカネハナゴイ、キンギョハナダイ、クマノミ、ナデシコカクレエビ|ISG_W|osaki|{PN}|{pn('%e7%a0%82%e5%9c%b0%e3%81%ab%e8%ba%ab%e3%82%92%e9%9a%a0%e3%81%99')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6270087-840x630.jpg
2026-06-27|ヤマブキスズメダイ、ネムリブカ|ISG_W|osaki|{PN}|{pn('%e7%a0%82%e5%9c%b0%e3%81%ab%e8%ba%ab%e3%82%92%e9%9a%a0%e3%81%99')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6270075-840x630.jpg
2026-06-28|アカククリ、ハタタテダイ|TAK||{PN}|{pn('%ef%bc%93%e5%8c%b9%e3%81%ae%e3%83%84%e3%82%ab%e3%82%a8%e3%82%a4')}|竹富島漁礁|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6280062-840x630.jpg
2026-06-28|コモンシコロサンゴ、モンツキスズメダイ、ウスモモテンジクダイ、デバスズメダイ|TAK||{PN}|{pn('%ef%bc%93%e5%8c%b9%e3%81%ae%e3%83%84%e3%82%ab%e3%82%a8%e3%82%a4')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6280069-840x630.jpg
2026-06-28|ホンソメワケベラ|TAK||{PN}|{pn('%ef%bc%93%e5%8c%b9%e3%81%ae%e3%83%84%e3%82%ab%e3%82%a8%e3%82%a4')}|竹富島海底温泉|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6280092-840x630.jpg
2026-06-28|ツカエイ、ハダカハオコゼ、ナンヨウハギ|KOH||{PN}|{pn('%ef%bc%93%e5%8c%b9%e3%81%ae%e3%83%84%e3%82%ab%e3%82%a8%e3%82%a4')}|浜島東|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6280005-840x630.jpg
2026-06-29|ギンガメアジ|ISG_W|nagurabay|{PN}|{pn('%e7%b1%b3%e5%8e%9f%e3%83%bb%e8%8d%92%e5%b7%9d%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%b8%e9%81%a0%e5%be%81')}|名蔵湾ビッグゲーム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6290020-840x630.jpg
2026-06-29|スミレナガハナダイ|ISG_W|yonehara|{PN}|{pn('%e7%b1%b3%e5%8e%9f%e3%83%bb%e8%8d%92%e5%b7%9d%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%b8%e9%81%a0%e5%be%81')}|米原Wリーフ北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6290033-840x630.jpg
2026-06-29|ウスモモテンジクダイ、キンメモドキ、クロスジスカシテンジクダイ、ヒレグロコショウダイ、アオギハゼ|ISG_W||{PN}|{pn('%e7%b1%b3%e5%8e%9f%e3%83%bb%e8%8d%92%e5%b7%9d%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%b8%e9%81%a0%e5%be%81')}|荒川Wアーチ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6290084-840x630.jpg
2026-06-30|アカククリ|ISG_W|ogamizaki|{PN}|{pn('6%e6%9c%88%e6%9c%80%e5%be%8c%e3%81%af')}|御神崎灯台下南|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/DJI_20260630111900_0003_D-840x630.jpg
2026-06-30|マンタ|ISG_W|manta|{PN}|{pn('6%e6%9c%88%e6%9c%80%e5%be%8c%e3%81%af')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/06/P6300013-840x630.jpg
2026-07-01|エリグロギンポ|ISG_W|ogamizaki|{PN}|{pn('%e5%a4%8f%e6%9c%ac%e7%95%aa7%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88')}|御神崎タートルキッス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7010009-840x630.jpg
2026-07-01|カクレクマノミ、ハマクマノミ、ミナミハタンポ|ISG_W|ogamizaki|{PN}|{pn('%e5%a4%8f%e6%9c%ac%e7%95%aa7%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7010042-840x630.jpg
2026-07-01|マンタ|ISG_W|manta|{PN}|{pn('%e5%a4%8f%e6%9c%ac%e7%95%aa7%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7010079-840x630.jpg
2026-07-02|マンタ|ISG_W|manta|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%93%e6%9e%9a')}|川平石崎マンタロード|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7020002-840x630.jpg
2026-07-02|テングカワハギ、イシガキカエルウオ|ISG_W|manta|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%93%e6%9e%9a')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7020012-840x630.jpg
2026-07-02|マンタ|ISG_W|manta|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%93%e6%9e%9a')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7020024-840x630.jpg
2026-07-03|アオウミガメ、スミレナガハナダイ|ISG_W|osaki|{PN}|{pn('%e8%a8%88%ef%bc%93%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%a8')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7030030-840x630.jpg
2026-07-03|マンタ|ISG_W|manta|{PN}|{pn('%e8%a8%88%ef%bc%93%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%a8')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7030061-840x630.jpg
2026-07-04|アカククリ、ハナヒゲウツボ|ISG_W|osaki|{PN}|{pn('%e6%b5%b7%e7%a5%9e%e9%99%8d%e8%87%a8')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7040011-840x630.jpg
2026-07-04|スミレナガハナダイ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e6%b5%b7%e7%a5%9e%e9%99%8d%e8%87%a8')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7040036-840x630.jpg
2026-07-04|マンタ|ISG_W|manta|{PN}|{pn('%e6%b5%b7%e7%a5%9e%e9%99%8d%e8%87%a8')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7040056-840x630.jpg
2026-07-06|ヒレナガネジリンボウ、コトブキテッポウエビ|ISG_W|osaki|{PN}|{pn('%e8%89%b2%e3%82%93%e3%81%aa%e7%94%9f%e7%89%a9%e3%82%92')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7060018-840x630.jpg
2026-07-06|ウミウシカクレエビ、ハマクマノミ|ISG_W|osaki|{PN}|{pn('%e8%89%b2%e3%82%93%e3%81%aa%e7%94%9f%e7%89%a9%e3%82%92')}|大崎ミノカサゴ宮殿|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7060077-840x630.jpg
2026-07-06|イシガキカエルウオ、テングカワハギ|ISG_W|osaki|{PN}|{pn('%e8%89%b2%e3%82%93%e3%81%aa%e7%94%9f%e7%89%a9%e3%82%92')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7060064-840x630.jpg
2026-07-06|グルクン、ハナゴイ|ISG_W|manta|{PN}|{pn('%e8%89%b2%e3%82%93%e3%81%aa%e7%94%9f%e7%89%a9%e3%82%92')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7060057-840x630.jpg
2026-07-07|ハナヒゲウツボ、イロブダイ、オドリハゼ、ダンスゴビーシュリンプ|ISG_W|osaki|{PN}|{pn('%e4%b8%83%e5%a4%95%e3%81%ab%e9%a1%98%e3%81%84%e3%81%af')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7070019-840x630.jpg
2026-07-07|アオウミガメ、ハナゴイ、アカネハナゴイ|ISG_W|osaki|{PN}|{pn('%e4%b8%83%e5%a4%95%e3%81%ab%e9%a1%98%e3%81%84%e3%81%af')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7070053-840x630.jpg
2026-07-08|イシガキカエルウオ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a8%e3%81%ae%e5%89%8d%e3%81%ab%ef%bc%81')}|大崎ウミカラマツの根/カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7080111-840x630.jpg
2026-07-15|ハマクマノミ、ネッタイミノカサゴ|ISG_W|nagurabay|{PN}|{pn('%e5%90%8d%e8%94%b5%e3%81%ae')}|名蔵湾ウエストサイド|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7150009-840x630.jpg
2026-07-15|クロスジスカシテンジクダイ|ISG_W|nagurabay|{PN}|{pn('%e5%90%8d%e8%94%b5%e3%81%ae')}|名蔵湾ララランド|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7150060-473x630.jpg
2026-07-16|ウミガメ|ISG_W|ogamizaki|{PN}|{pn('%ef%bc%97%e6%9c%88%e6%97%a9%e3%81%8f%e3%82%82%e6%8a%98%e3%82%8a%e8%bf%94%e3%81%97')}|御神崎タートルキッス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260716095855_0008_D-840x630.jpg
2026-07-16|ハタタテハゼ|ISG_W|ogamizaki|{PN}|{pn('%ef%bc%97%e6%9c%88%e6%97%a9%e3%81%8f%e3%82%82%e6%8a%98%e3%82%8a%e8%bf%94%e3%81%97')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7160015-840x630.jpg
2026-07-16|マンタ|ISG_W|manta|{PN}|{pn('%ef%bc%97%e6%9c%88%e6%97%a9%e3%81%8f%e3%82%82%e6%8a%98%e3%82%8a%e8%bf%94%e3%81%97')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7160038-840x630.jpg
2026-07-17|ハナゴイ、センジュイソギンチャク、カクレクマノミ、コクテンフグ|ISG_W|sakieda|{PN}|{pn('%e5%b4%8e%e6%9e%9d%e3%83%bb%e7%9f%b3%e5%b4%8e%e3%81%b8')}|崎枝パラダイス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7170010-840x630.jpg
2026-07-17|エリグロギンポ、ヘラジカハナヤサイサンゴ、カスリフサカサゴ|ISG_W|sakieda|{PN}|{pn('%e5%b4%8e%e6%9e%9d%e3%83%bb%e7%9f%b3%e5%b4%8e%e3%81%b8')}|崎枝ビッグアーチ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7170037-473x630.jpg
2026-07-18|マンタ|ISG_W|manta|{PN}|{pn('%e6%9c%9d%e4%b8%80%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%b8')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7180002-840x630.jpg
2026-07-18|アカネハナゴイ|ISG_W|osaki|{PN}|{pn('%e6%9c%9d%e4%b8%80%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%b8')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7180036-840x630.jpg
2026-07-18|デバスズメダイ、ヨスジフエダイ、アカシマシラヒゲエビ|TAK||{PN}|{pn('%e6%9c%9d%e4%b8%80%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%b8')}|竹富島ジャガイモ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7180050-840x630.jpg
2026-07-18|バラクーダ|TAK||{PN}|{pn('%e6%9c%9d%e4%b8%80%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%b8')}|竹富島トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260718154924_0032_D-840x630.jpg
2026-07-19|コモンシコロサンゴ、ウスモモテンジクダイ|ISG_W|nagurabay|{PN}|{pn('%e8%b6%85%e8%87%b3%e8%bf%91%e8%b7%9d%e9%9b%a2%e3%82%92')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7190009-840x630.jpg
2026-07-19|カノコイセエビ|ISG_W|ogamizaki|{PN}|{pn('%e8%b6%85%e8%87%b3%e8%bf%91%e8%b7%9d%e9%9b%a2%e3%82%92')}|御神崎灯台下南|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260719124828_0010_D-840x630.jpg
2026-07-19|マンタ|ISG_W|manta|{PN}|{pn('%e8%b6%85%e8%87%b3%e8%bf%91%e8%b7%9d%e9%9b%a2%e3%82%92')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260719140520_0020_D-840x630.jpg
2026-07-20|タイマイ、ナデシコカクレエビ|ISG_W|sakieda|{PN}|{pn('%e6%b5%b7%e3%81%ae%e6%97%a5')}|崎枝パラダイス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7200043-840x630.jpg
2026-07-20|アカメハゼ、ゴシキエビ|TAK||{PN}|{pn('%e6%b5%b7%e3%81%ae%e6%97%a5')}|竹富島ライフライン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7200052-840x630.jpg
2026-07-23|デバスズメダイ|TAK||{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ae%e6%a5%bd%e5%9c%92%e3%81%a7')}|竹富島ジャガリコ（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260723093425_0028_D-840x630.jpg
2026-07-23|アオウミガメ、ヒレボシミノカサゴ、ハナミノカサゴ|ISG_W|osaki|{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ae%e6%a5%bd%e5%9c%92%e3%81%a7')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7230002-840x630.jpg
2026-07-23|マンタ|ISG_W|manta|{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ae%e6%a5%bd%e5%9c%92%e3%81%a7')}|川平石崎マンタスタジアム|
2026-07-24|アカネハナゴイ、キンギョハナダイ、ハナゴイ、ウスモモテンジクダイ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a812%e5%8f%b7%e3%81%ae%e5%bd%b1%e9%9f%bf%e3%81%af')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260724090718_0004_D-840x630.jpg
2026-07-24|オオアカホシサンゴガニ、カサイダルマハゼ|ISG_W|sakieda|{PN}|{pn('%e5%8f%b0%e9%a2%a812%e5%8f%b7%e3%81%ae%e5%bd%b1%e9%9f%bf%e3%81%af')}|崎枝ビッグアーチ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7240059-840x630.jpg
2026-07-24|ウミガメ|ISG_W|manta|{PN}|{pn('%e5%8f%b0%e9%a2%a812%e5%8f%b7%e3%81%ae%e5%bd%b1%e9%9f%bf%e3%81%af')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7240066-840x630.jpg
2026-07-25|アオウミガメ|ISG_W|osaki|{PN}|{pn('%e5%85%89%e3%81%ae%e3%82%a2%e3%83%bc%e3%83%81%e3%82%92%e6%8a%9c%e3%81%91%e3%81%a6')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7250007-840x630.jpg
2026-07-25|クマノミ、カクレクマノミ、モンツキカエルウオ|ISG_W|ogamizaki|{PN}|{pn('%e5%85%89%e3%81%ae%e3%82%a2%e3%83%bc%e3%83%81%e3%82%92%e6%8a%9c%e3%81%91%e3%81%a6')}|御神崎灯台北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7250028-840x630.jpg
2026-07-25|イシガキカエルウオ、マンタ、ネムリブカ|ISG_W|manta|{PN}|{pn('%e5%85%89%e3%81%ae%e3%82%a2%e3%83%bc%e3%83%81%e3%82%92%e6%8a%9c%e3%81%91%e3%81%a6')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7250061-840x630.jpg
2026-07-26|カクレクマノミ、ハマクマノミ、スカシテンジクダイ、グルクン、ヨスジフエダイ|KUR||{PN}|{pn('%e9%8a%80%e6%b2%b3%e3%81%ae%e3%82%88%e3%81%86%e3%81%aa')}|黒島テラピー（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7260012-840x630.jpg
2026-07-26|スカシテンジクダイ、グルクン、ホシテンス|KUR||{PN}|{pn('%e9%8a%80%e6%b2%b3%e3%81%ae%e3%82%88%e3%81%86%e3%81%aa')}|黒島ホワイトベース|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260726105930_0011_D-840x630.jpg
2026-07-26|アオウミガメ、タイマイ|KUR||{PN}|{pn('%e9%8a%80%e6%b2%b3%e3%81%ae%e3%82%88%e3%81%86%e3%81%aa')}|黒島V字/タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7260041-840x630.jpg
2026-07-27|ヨスジフエダイ、ヤシャハゼ|TAK||{PN}|{pn('%e3%81%be%e3%81%a0%e5%b1%85%e3%81%a6%e3%81%8f%e3%82%8c%e3%81%be%e3%81%97%e3%81%9f%e3%82%88%e3%82%a2%e3%82%b1%e3%83%9c%e3%83%8e%e3%83%8f%e3%82%bc')}|竹富島ビタローの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7270005-840x630.jpg
2026-07-27|カシワハナダイ、フタイロハナゴイ、ギンガハゼ|TAK||{PN}|{pn('%e3%81%be%e3%81%a0%e5%b1%85%e3%81%a6%e3%81%8f%e3%82%8c%e3%81%be%e3%81%97%e3%81%9f%e3%82%88%e3%82%a2%e3%82%b1%e3%83%9c%e3%83%8e%e3%83%8f%e3%82%bc')}|竹富島トンガリの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7270060-840x630.jpg
2026-07-27|アケボノハゼ、ニチリンダテハゼ|ISG_W|osaki|{PN}|{pn('%e3%81%be%e3%81%a0%e5%b1%85%e3%81%a6%e3%81%8f%e3%82%8c%e3%81%be%e3%81%97%e3%81%9f%e3%82%88%e3%82%a2%e3%82%b1%e3%83%9c%e3%83%8e%e3%83%8f%e3%82%bc')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7270122-840x630.jpg
2026-07-27|マンタ|ISG_W|manta|{PN}|{pn('%e3%81%be%e3%81%a0%e5%b1%85%e3%81%a6%e3%81%8f%e3%82%8c%e3%81%be%e3%81%97%e3%81%9f%e3%82%88%e3%82%a2%e3%82%b1%e3%83%9c%e3%83%8e%e3%83%8f%e3%82%bc')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7270151-840x630.jpg
2026-07-28|ミナミハタンポ|ISG_W|ogamizaki|{PN}|{pn('%e3%82%a2%e3%83%89%e3%83%99%e3%83%b3%e3%83%81%e3%83%a3%e3%83%bc%e3%83%80%e3%82%a4%e3%83%96%e6%9c%80%e9%ab%98%ef%bd%9e')}|御神崎南エビ穴|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260728112812_0018_D-840x630.jpg
2026-07-29|グルクン、マンタ|ISG_W|manta|{PN}|{pn('%e6%9c%9d%e4%b8%80%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%81')}|川平石崎マンタシティ（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260729092417_0007_D-840x630.jpg
2026-07-29|アオウミガメ|ISG_W|osaki|{PN}|{pn('%e6%9c%9d%e4%b8%80%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%81')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/GOPR2500-551x630.jpg
2026-07-30|グルクン|KUR||{PN}|{pn('%e6%9c%80%e5%8d%97%e7%ab%af%e3%81%b8')}|黒島ホワイトベース|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/DJI_20260730091210_0009_D-840x630.jpg
2026-07-31|アオウミガメ、ハナビラクマノミ、ハナヒゲウツボ|ISG_W|osaki|{PN}|{pn('%e5%b9%bc%e9%ad%9a%e3%81%af%e3%82%88%e3%81%8f%e8%a6%8b%e3%82%8b%e3%81%91%e3%81%a9')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7310027-840x630.jpg
2026-07-31|キンギョハナダイ、アカネハナゴイ、ハナゴイ、ネムリブカ|ISG_W|osaki|{PN}|{pn('%e5%b9%bc%e9%ad%9a%e3%81%af%e3%82%88%e3%81%8f%e8%a6%8b%e3%82%8b%e3%81%91%e3%81%a9')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/07/P7310030-840x630.jpg
2026-08-01|アカククリ、カクレクマノミ|ISG_W|osaki|{PN}|{pn('8%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88%e3%81%ae')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/DJI_20260801092618_0004_D-473x630.jpg
2026-08-01|アカネハナゴイ、キンギョハナダイ|ISG_W|osaki|{PN}|{pn('8%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88%e3%81%ae')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/DJI_20260801104507_0015_D-473x630.jpg
2026-08-01|テングカワハギ、アオウミガメ|ISG_W|manta|{PN}|{pn('8%e6%9c%88%e3%82%b9%e3%82%bf%e3%83%bc%e3%83%88%e3%81%ae')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8010040-840x630.jpg
2026-08-02|アオウミガメ、タイマイ、ハナビラクマノミ、カクレクマノミ、チンアナゴ|ISG_W|osaki|{PN}|{pn('%e7%a5%9e%e3%80%85%e3%81%97%e3%81%84%e3%82%b7%e3%83%ab%e3%82%a8%e3%83%83%e3%83%88')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8020009-840x630.jpg
2026-08-02|クマノミ、ニセアカホシカクレエビ、イシガキカエルウオ|ISG_W|osaki|{PN}|{pn('%e7%a5%9e%e3%80%85%e3%81%97%e3%81%84%e3%82%b7%e3%83%ab%e3%82%a8%e3%83%83%e3%83%88')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8020055-840x630.jpg
2026-08-02|マンタ|ISG_W|manta|{PN}|{pn('%e7%a5%9e%e3%80%85%e3%81%97%e3%81%84%e3%82%b7%e3%83%ab%e3%82%a8%e3%83%83%e3%83%88')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8020085-840x630.jpg
2026-08-03|グルクン、リュウキュウイソバナ、クダゴンベ、スカシテンジクダイ|PNR||{PN}|{pn('%e6%b3%a2%e7%85%a7%e9%96%93%e5%b3%b6%ef%bc%86%e8%a5%bf%e8%a1%a8%e5%b3%b6')}|パナリ竜宮の根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/DJI_20260803091212_0009_D-840x630.jpg
2026-08-03|ナンヨウハギ|HTR||{PN}|{pn('%e6%b3%a2%e7%85%a7%e9%96%93%e5%b3%b6%ef%bc%86%e8%a5%bf%e8%a1%a8%e5%b3%b6')}|波照間島アザミの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8030043-840x630.jpg
2026-08-04|アオギハゼ|ISG_E||{PN}|{pn('%e7%93%b6%e3%81%ab%e4%bd%8f%e3%82%80%e3%83%8a%e3%82%ab%e3%83%a2%e3%83%88%e3%82%a4%e3%83%ad%e3%83%af%e3%82%b1%e3%83%8f%e3%82%bc')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8040006-473x630.jpg
2026-08-04|ナカモトイロワケハゼ、ニセゴイシウツボ、ハナゴイ|ISG_W|osaki|{PN}|{pn('%e7%93%b6%e3%81%ab%e4%bd%8f%e3%82%80%e3%83%8a%e3%82%ab%e3%83%a2%e3%83%88%e3%82%a4%e3%83%ad%e3%83%af%e3%82%b1%e3%83%8f%e3%82%bc')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8040056-473x630.jpg
2026-08-04|アオウミガメ、ハタタテハゼ、アケボノハゼ|ISG_W|osaki|{PN}|{pn('%e7%93%b6%e3%81%ab%e4%bd%8f%e3%82%80%e3%83%8a%e3%82%ab%e3%83%a2%e3%83%88%e3%82%a4%e3%83%ad%e3%83%af%e3%82%b1%e3%83%8f%e3%82%bc')}|大崎ハナゴイリーフ（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8040094-840x630.jpg
2026-08-06|ホンソメワケベラ、アカネハナゴイ、スミレナガハナダイ、ハマクマノミ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a8%e3%81%ae%e5%89%8d')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8060001-473x630.jpg
2026-08-11|ゴシキエビ|ISG_W|nagurabay|{PN}|{pn('%e5%8f%b0%e9%a2%a8%e6%98%8e%e3%81%91%e4%b8%80%e7%99%ba%e7%9b%ae%e3%81%ae')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8110066-473x630.jpg
2026-08-11|テングカワハギ|KOH||{PN}|{pn('%e5%8f%b0%e9%a2%a8%e6%98%8e%e3%81%91%e4%b8%80%e7%99%ba%e7%9b%ae%e3%81%ae')}|カヤマ北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8110041-840x630.jpg
2026-08-11|カクレクマノミ|KOH||{PN}|{pn('%e5%8f%b0%e9%a2%a8%e6%98%8e%e3%81%91%e4%b8%80%e7%99%ba%e7%9b%ae%e3%81%ae')}|ドルフィンケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8110031-840x630.jpg
2026-08-12|グルクン、クロオビアトヒキテンジクダイ|TAK||{PN}|{pn('%e9%ad%9a%e3%81%ae%e9%9b%86%e3%81%86%e3%82%b8%e3%83%a3%e3%83%b3%e3%82%b0%e3%83%ab%e3%82%b8%e3%83%a0')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8120029-473x630.jpg
2026-08-13|スカシテンジクダイ|TAK||{PN}|{pn('%e3%81%8a%e7%9b%86%e4%bc%91%e3%81%bf%e5%88%9d%e6%97%a5%e3%81%af')}|竹富島ミドルブック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8130015-840x630.jpg
2026-08-13|ギンガハゼ|TAK||{PN}|{pn('%e3%81%8a%e7%9b%86%e4%bc%91%e3%81%bf%e5%88%9d%e6%97%a5%e3%81%af')}|竹富島トンガリの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8130023-840x630.jpg
2026-08-13|コモンシコロサンゴ、デバスズメダイ|TAK||{PN}|{pn('%e3%81%8a%e7%9b%86%e4%bc%91%e3%81%bf%e5%88%9d%e6%97%a5%e3%81%af')}|竹富ジャガイモの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8130060-840x630.jpg
2026-08-14|カクレクマノミ|ISG_N||{PN}|{pn('%e9%87%8e%e5%8e%9f%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%b8')}|野原ケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8140004-840x630.jpg
2026-08-14|マダラトビエイ、アオウミガメ、タイマイ|ISG_N||{PN}|{pn('%e9%87%8e%e5%8e%9f%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%b8')}|野原ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/GOPR2766-551x630.jpg
2026-08-14|カミソリウオ|ISG_N||{PN}|{pn('%e9%87%8e%e5%8e%9f%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%b8')}|野原ホール|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8140029-840x630.jpg
2026-08-15|アカネハナゴイ、キンギョハナダイ|ISG_W|osaki|{PN}|{pn('%e7%9b%86%e4%bc%91%e3%81%bf%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%81')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/GOPR2804-720x630.jpg
2026-08-15|アオウミガメ、チンアナゴ|ISG_W|osaki|{PN}|{pn('%e7%9b%86%e4%bc%91%e3%81%bf%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%81')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/GOPR2832-720x630.jpg
2026-08-15|マンタ|ISG_W|manta|{PN}|{pn('%e7%9b%86%e4%bc%91%e3%81%bf%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8150036-840x630.jpg
2026-08-16|アカククリ、ハマサンゴ、キンメモドキ、クロスジスカシテンジクダイ|ISG_W|osaki|{PN}|{pn('%ef%bc%93%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e9%80%a3%e3%81%aa%e3%81%a3%e3%81%a6')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8160008-473x630.jpg
2026-08-16|ハナゴイ、アオウミガメ|ISG_W|ogamizaki|{PN}|{pn('%ef%bc%93%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e9%80%a3%e3%81%aa%e3%81%a3%e3%81%a6')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8160027-840x630.jpg
2026-08-16|マンタ|ISG_W|manta|{PN}|{pn('%ef%bc%93%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e9%80%a3%e3%81%aa%e3%81%a3%e3%81%a6')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/DJI_20260816133336_0013_D-840x630.jpg
2026-08-17|ナカモトイロワケハゼ、ヒレナガネジリンボウ、ヒレボシミノカサゴ、アオギハゼ、ハタタテハゼ|ISG_W|osaki|{PN}|{pn('%e3%83%9e%e3%82%af%e3%83%ad%e3%83%80%e3%82%a4%e3%83%96%e3%81%a7')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8170022-819x630.jpg
2026-08-18|ナガレハナサンゴ、ハナミノカサゴ|ISG_W|nagurabay|{PN}|{pn('%e5%90%8d%e8%94%b5%e6%b9%be%ef%bc%86%e5%a4%a7%e5%b4%8e%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%a7')}|名蔵湾モエキュン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8180275-840x630.jpg
2026-08-18|クマノミ、チンアナゴ、ツバメウオ|ISG_W|osaki|{PN}|{pn('%e5%90%8d%e8%94%b5%e6%b9%be%ef%bc%86%e5%a4%a7%e5%b4%8e%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%a7')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8180294-840x630.jpg
2026-08-18|ツノダシ、ナンヨウハギ|ISG_W|nagurabay|{PN}|{pn('%e5%90%8d%e8%94%b5%e6%b9%be%ef%bc%86%e5%a4%a7%e5%b4%8e%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%a7')}|名蔵湾シャングリラ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/GOPR2898-720x630.jpg
2026-08-19|ネムリブカ、ナガレハナサンゴ、ナデシコカクレエビ、ニセアカホシカクレエビ|ISG_W|osaki|{PN}|{pn('%e5%a4%a7%e5%b4%8e%e3%82%a8%e3%83%aa%e3%82%a2')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8190008-840x630.jpg
2026-08-19|チンアナゴ、ホンソメワケベラ、アオウミガメ、ホシテンス|ISG_W|osaki|{PN}|{pn('%e5%a4%a7%e5%b4%8e%e3%82%a8%e3%83%aa%e3%82%a2')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8190017-840x630.jpg
2026-08-19|スミレナガハナダイ、アオギハゼ、クロスジスカシテンジクダイ、ハナミノカサゴ|ISG_W|osaki|{PN}|{pn('%e5%a4%a7%e5%b4%8e%e3%82%a8%e3%83%aa%e3%82%a2')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8190080-840x630.jpg
2026-08-20|ハナゴイ、アオウミガメ、ハマクマノミ|ISG_W|osaki|{PN}|{pn('%e3%83%80%e3%83%96%e3%83%ab%e3%83%ac%e3%82%a4%e3%83%b3%e3%83%9c%ef%bd%9e')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8200004-840x630.jpg
2026-08-20|ウメイロモドキ、クロスジスカシテンジクダイ、ロウニンアジ、ギンガメアジ|ISG_W|yarabuzaki|{PN}|{pn('%e3%83%80%e3%83%96%e3%83%ab%e3%83%ac%e3%82%a4%e3%83%b3%e3%83%9c%ef%bd%9e')}|ヤラブ崎豆腐岩|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8200038-840x630.jpg
2026-08-20|ホンソメワケベラ|ISG_W|manta|{PN}|{pn('%e3%83%80%e3%83%96%e3%83%ab%e3%83%ac%e3%82%a4%e3%83%b3%e3%83%9c%ef%bd%9e')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8200053-840x630.jpg
2026-08-21|アカククリ、ハタタテダイ、タテジマキンチャクダイ|TAK||{PN}|{pn('%e3%83%89%e3%83%ad%e3%83%83%e3%83%97%e3%82%aa%e3%83%95%e3%81%ae%e5%a3%81%e3%81%ab%e3%81%af')}|竹富島パヤオ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8210011-840x630.jpg
2026-08-21|クロスジスカシテンジクダイ、ネムリブカ、マダラトビエイ|IRI||{PN}|{pn('%e3%83%89%e3%83%ad%e3%83%83%e3%83%97%e3%82%aa%e3%83%95%e3%81%ae%e5%a3%81%e3%81%ab%e3%81%af')}|西表島野原ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8210039-840x630.jpg
2026-08-21|アカマツカサ、ミナミハタンポ、セジロクマノミ、ナデシコカクレエビ|KOH||{PN}|{pn('%e3%83%89%e3%83%ad%e3%83%83%e3%83%97%e3%82%aa%e3%83%95%e3%81%ae%e5%a3%81%e3%81%ab%e3%81%af')}|嘉弥真島ドルフィンケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8210034-473x630.jpg
2026-08-22|クロオビアトヒキテンジクダイ|TAK||{PN}|{pn('%e4%bd%8e%e6%b0%97%e5%9c%a7%e3%81%8b%e3%82%89%e3%81%ae%e5%8f%b0%e9%a2%a8%ef%bc%9f%ef%bc%81')}|竹富島ジャガリコの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8220012-840x630.jpg
2026-08-22|センジュイソギンチャク、カクレクマノミ、アオウミガメ、グルクン|IRI||{PN}|{pn('%e4%bd%8e%e6%b0%97%e5%9c%a7%e3%81%8b%e3%82%89%e3%81%ae%e5%8f%b0%e9%a2%a8%ef%bc%9f%ef%bc%81')}|西表島サンシンパラダイス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8220070-840x630.jpg
2026-08-23|キンメモドキ、クロスジスカシテンジクダイ|ISG_N||{PN}|{pn('%e9%8a%80%e6%b2%b3%e3%81%ae%e3%82%88%e3%81%86%e3%81%aa%e3%82%ad%e3%83%a9%e3%82%ad%e3%83%a9')}|野原エンジェルケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8230042-840x630.jpg
2026-08-23|ロクセンスズメダイ、カクレクマノミ、セジロクマノミ|KOH||{PN}|{pn('%e9%8a%80%e6%b2%b3%e3%81%ae%e3%82%88%e3%81%86%e3%81%aa%e3%82%ad%e3%83%a9%e3%82%ad%e3%83%a9')}|カヤマ北|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8230008-840x630.jpg
2026-08-24|キンメモドキ|ISG_N||{PN}|{pn('%e9%87%8e%e5%8e%9f%e6%9b%bd%e6%a0%b9%e3%83%9e%e3%83%b3%e3%82%bf')}|野原エンジェルケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8240013-840x630.jpg
2026-08-24|マンタ、イソマグロ|ISG_N||{PN}|{pn('%e9%87%8e%e5%8e%9f%e6%9b%bd%e6%a0%b9%e3%83%9e%e3%83%b3%e3%82%bf')}|野原曽根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8240033-840x630.jpg
2026-12-14|ハマクマノミ|ISG_E||{PN}|{pn('%e4%b9%85%e3%80%85%e3%81%ae%e3%83%aa%e3%83%95%e3%83%ac%e3%83%83%e3%82%b7%e3%83%a5%e3%83%80%e3%82%a4%e3%83%96')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/GOPR5086-720x630.jpg
2026-12-18|クダゴンベ、ハナゴンベ、アオウミガメ|KUR||{PN}|{pn('%e6%8a%9c%e7%be%a4%e3%81%99%e3%81%8e%e3%82%8b%e6%b5%b7%e3%81%ab%e3%81%af')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC180004-840x630.jpg
2026-12-18|ヨコシマクロダイ、バラフエダイ、アカマツカサ、ヒレグロコショウダイ、ゴシキエビ、モンツキカエルウオ、マンタ|KUR||{PN}|{pn('%e6%8a%9c%e7%be%a4%e3%81%99%e3%81%8e%e3%82%8b%e6%b5%b7%e3%81%ab%e3%81%af')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC180035-473x630.jpg
2026-12-18|スカシテンジクダイ、グルクン|KUR||{PN}|{pn('%e6%8a%9c%e7%be%a4%e3%81%99%e3%81%8e%e3%82%8b%e6%b5%b7%e3%81%ab%e3%81%af')}|黒島ホワイトベース|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC180051-840x630.jpg
2026-12-19|アオウミガメ|KUR||{PN}|{pn('%e3%82%ab%e3%83%a1%e3%81%a8%e3%83%84%e3%83%bc%e3%82%b7%e3%83%a7%e3%83%88')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/GOPR5154-720x630.jpg
2026-12-19|カスミチョウチョウウオ、ノコギリダイ|PNR||{PN}|{pn('%e3%82%ab%e3%83%a1%e3%81%a8%e3%83%84%e3%83%bc%e3%82%b7%e3%83%a7%e3%83%88')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC190017-840x630.jpg
2026-12-20|セジロクマノミ、ハマクマノミ、クマノミ、ミツボシクロスズメダイ、アカマツカサ、チョウチョウウオ|ISG_E||{PN}|{pn('%e5%b3%b6%e9%99%b0%e3%81%ae%e6%9d%b1%e6%b5%b7%e5%b2%b8%e3%81%a7')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC200036-840x630.jpg
2026-08-25|グルクン、ナンヨウハギ、ミナミギンポ|TAK||{PN}|{pn('%e5%8f%b0%e9%a2%a818%e5%8f%b7%e3%81%8c%e6%8e%a5%e8%bf%91%e4%b8%ad%e3%81%ae%e7%9f%b3%e5%9e%a3%e5%b3%b6')}|竹富島ミドルブック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8250018-840x630.jpg
2026-08-25|チンアナゴ、ホシテンス、カクレクマノミ、ヒレナガネジリンボウ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a818%e5%8f%b7%e3%81%8c%e6%8e%a5%e8%bf%91%e4%b8%ad%e3%81%ae%e7%9f%b3%e5%9e%a3%e5%b3%b6')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8250006-840x630.jpg
2026-08-25|ヒレボシミノカサゴ、クロスジスカシテンジクダイ、ケサガケベラ、イソギンチャクエビ、ウミガメ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a818%e5%8f%b7%e3%81%8c%e6%8e%a5%e8%bf%91%e4%b8%ad%e3%81%ae%e7%9f%b3%e5%9e%a3%e5%b3%b6')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8250053-840x630.jpg
2026-08-28|チンアナゴ、クロスジスカシテンジクダイ、キンメモドキ、アカククリ|ISG_W|osaki|{PN}|{pn('%e3%81%93%e3%81%ae%e6%99%82%e6%9c%9f%e3%81%a7%e3%81%af%e7%8f%8d%e3%81%97%e3%81%84%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8280003-840x630.jpg
2026-08-28|コブシメ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%81%93%e3%81%ae%e6%99%82%e6%9c%9f%e3%81%a7%e3%81%af%e7%8f%8d%e3%81%97%e3%81%84%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8280027-840x630.jpg
2026-08-28|ユビエダハマサンゴ、キンギョハナダイ、アカネハナゴイ、ニセゴイシウツボ、クラカオスズメダイ|ISG_W|osaki|{PN}|{pn('%e3%81%93%e3%81%ae%e6%99%82%e6%9c%9f%e3%81%a7%e3%81%af%e7%8f%8d%e3%81%97%e3%81%84%e3%82%b3%e3%83%96%e3%82%b7%e3%83%a1')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8280071-840x630.jpg
2026-08-29|クマノミ、タイマイ|ISG_W|manta|{PN}|{pn('%e5%a4%a7%e3%81%8d%e3%81%aa%e3%82%ab%e3%83%a1%e3%81%a8')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8290014-840x630.jpg
2026-08-29|カクレクマノミ、ハマクマノミ、チンアナゴ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e5%a4%a7%e3%81%8d%e3%81%aa%e3%82%ab%e3%83%a1%e3%81%a8')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8290035-840x630.jpg
2026-08-30|ハナゴイ、マンタ|ISG_W|manta|{PN}|{pn('%e3%81%a9%e3%81%a9%e3%83%bc%e3%82%93%e3%81%a8%e3%83%9e%e3%83%b3%e3%82%bf%e7%99%bb%e5%a0%b4')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8300008-840x630.jpg
2026-08-30|リングアイジョーフィッシュ、クロスジスカシテンジクダイ、ヒレボシミノカサゴ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%81%a9%e3%81%a9%e3%83%bc%e3%82%93%e3%81%a8%e3%83%9e%e3%83%b3%e3%82%bf%e7%99%bb%e5%a0%b4')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8300045-840x630.jpg
2026-08-30|テングカワハギ|TAK||{PN}|{pn('%e3%81%a9%e3%81%a9%e3%83%bc%e3%82%93%e3%81%a8%e3%83%9e%e3%83%b3%e3%82%bf%e7%99%bb%e5%a0%b4')}|竹富島ライフライン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/08/P8300095-473x630.jpg
2026-09-02|チンアナゴ、アカククリ、キンメモドキ、クロスジスカシテンジクダイ|ISG_W|osaki|{PN}|{pn('9%e6%9c%88%e3%81%ab%e5%85%a5%e3%81%a3%e3%81%a6%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e9%81%ad%e9%81%87%e7%8e%87up%ef%bc%81%ef%bc%9f')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9020001-840x630.jpg
2026-09-02|ヤマブキスズメダイ、アオウミガメ、ノコギリダイ|ISG_W|osaki|{PN}|{pn('9%e6%9c%88%e3%81%ab%e5%85%a5%e3%81%a3%e3%81%a6%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e9%81%ad%e9%81%87%e7%8e%87up%ef%bc%81%ef%bc%9f')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9020029-840x630.jpg
2026-09-02|マンタ|ISG_W|manta|{PN}|{pn('9%e6%9c%88%e3%81%ab%e5%85%a5%e3%81%a3%e3%81%a6%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e9%81%ad%e9%81%87%e7%8e%87up%ef%bc%81%ef%bc%9f')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9020078-840x630.jpg
2026-09-03|アオウミガメ|ISG_W|osaki|{PN}|{pn('%e6%b3%a1%e3%81%ae%e5%90%91%e3%81%93%e3%81%86%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf')}|大崎ハナゴイリーフ（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9030016-840x630.jpg
2026-09-03|マンタ|ISG_W|manta|{PN}|{pn('%e6%b3%a1%e3%81%ae%e5%90%91%e3%81%93%e3%81%86%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9030051-840x630.jpg
2026-09-04|ゴシキエビ、カクレクマノミ、ハナビラクマノミ、バラクーダ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%81%a7%e3%81%a3%e3%81%8b%e3%81%84%e3%83%90%e3%83%a9%e3%82%af%e3%83%bc%e3%83%80')}|大崎カメハウス/ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9040001-840x630.jpg
2026-09-05|ハナゴイ、ヘラジカハナヤサイサンゴ、カスリフサカサゴ|ISG_E|miyarabay|{PN}|{pn('%e8%99%b9%e3%81%8c%e6%8e%9b%e3%81%8b%e3%82%8b%e7%9f%b3%e5%9e%a3%e5%b3%b6')}|宮良湾ヤマショー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9050018-840x630.jpg
2026-09-05|アオウミガメ、クマノミ|ISG_E|miyarabay|{PN}|{pn('%e8%99%b9%e3%81%8c%e6%8e%9b%e3%81%8b%e3%82%8b%e7%9f%b3%e5%9e%a3%e5%b3%b6')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9050034-840x630.jpg
2026-09-05|アカホシカニダマシ、アオウミガメ|ISG_E||{PN}|{pn('%e8%99%b9%e3%81%8c%e6%8e%9b%e3%81%8b%e3%82%8b%e7%9f%b3%e5%9e%a3%e5%b3%b6')}|白保アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9050055-840x630.jpg
2026-09-06|オキナワスズメダイ|ISG_E||{PN}|{pn('%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%81%8f%e3%81%a6%e3%82%82')}|釜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9060022-840x630.jpg
2026-09-06|カスリフサカサゴ|ISG_E|miyarabay|{PN}|{pn('%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%81%8f%e3%81%a6%e3%82%82')}|宮良アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9060026-840x630.jpg
2026-09-06|クマノミ|ISG_E||{PN}|{pn('%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%81%8f%e3%81%a6%e3%82%82')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9060034-840x630.jpg
2026-09-07|アカハチハゼ、ヒナギンポ、モンツキカエルウオ、アオウミガメ、ハナゴイ、イチモンスズメダイ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%81%ae%e3%83%96%e3%83%ab%e3%83%bc')}|黒島カメパラ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9070008-840x630.jpg
2026-09-07|ネムリブカ、オオアカホシサンゴガニ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%81%ae%e3%83%96%e3%83%ab%e3%83%bc')}|黒島マンタステーション|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9070082-840x630.jpg
2026-09-08|クマノミ、アオウミガメ、ハナゴイ、ナデシコカクレエビ、ハマクマノミ、マダラトビエイ|ISG_E|miyarabay|{PN}|{pn('%e5%ae%ae%e8%89%af%e3%83%bb%e7%99%bd%e4%bf%9d%e3%81%ae%e6%b5%b7%e3%81%b8')}|宮良トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9080025-840x630.jpg
2026-09-08|モンツキカエルウオ、メガネモチノウオ、ネムリブカ|ISG_E||{PN}|{pn('%e5%ae%ae%e8%89%af%e3%83%bb%e7%99%bd%e4%bf%9d%e3%81%ae%e6%b5%b7%e3%81%b8')}|白保モンツキリーフ（浅場）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9080044-840x630.jpg
2026-09-09|ヤマブキスズメダイ、ハマクマノミ|ISG_W|osaki|{PN}|{pn('%e6%b5%b7%e8%8d%89%e3%81%bf%e3%81%9f%e3%81%84%e3%81%aa')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9090005-840x630.jpg
2026-09-09|アカククリ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e6%b5%b7%e8%8d%89%e3%81%bf%e3%81%9f%e3%81%84%e3%81%aa')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9090039-840x630.jpg
2026-09-09|ニチリンダテハゼ、クロスジスカシテンジクダイ|ISG_W|osaki|{PN}|{pn('%e6%b5%b7%e8%8d%89%e3%81%bf%e3%81%9f%e3%81%84%e3%81%aa')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9090067-840x630.jpg
2026-09-09|オドリハゼ、ダンスゴビーシュリンプ、シボリキンチャクフグ、カミソリウオ|ISG_W|osaki|{PN}|{pn('%e6%b5%b7%e8%8d%89%e3%81%bf%e3%81%9f%e3%81%84%e3%81%aa')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9090083-840x630.jpg
2026-09-10|ロクセンスズメダイ、ハマクマノミ、オキザヨリ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e5%a4%a7%e5%b4%8e%ef%bc%86%e5%ae%ae%e8%89%af%e6%b9%be%e3%81%b8')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/GOPR3209-720x630.jpg
2026-09-10|クロスジスカシテンジクダイ|ISG_W|yarabuzaki|{PN}|{pn('%e5%a4%a7%e5%b4%8e%ef%bc%86%e5%ae%ae%e8%89%af%e6%b9%be%e3%81%b8')}|ヤラブ崎コーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/LINE_ALBUM_20260910_260910_7-473x630.jpg
2026-09-10|ネムリブカ、ハナゴイ、グルクン、アオウミガメ|ISG_E|miyarabay|{PN}|{pn('%e5%a4%a7%e5%b4%8e%ef%bc%86%e5%ae%ae%e8%89%af%e6%b9%be%e3%81%b8')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/LINE_ALBUM_20260910_260910_2-473x630.jpg
2026-09-12|アオウミガメ、カクレクマノミ、ハナビラクマノミ|ISG_W|osaki|{PN}|{pn('%e4%b9%85%e3%81%97%e3%81%b6%e3%82%8a%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%b8%e4%bc%9a%e3%81%84%e3%81%ab')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9120022-473x630.jpg
2026-09-12|アカヒメジ、アカネハナゴイ、キンギョハナダイ|ISG_W|osaki|{PN}|{pn('%e4%b9%85%e3%81%97%e3%81%b6%e3%82%8a%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%b8%e4%bc%9a%e3%81%84%e3%81%ab')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9120035-840x630.jpg
2026-09-12|マンタ|ISG_W|manta|{PN}|{pn('%e4%b9%85%e3%81%97%e3%81%b6%e3%82%8a%e3%81%ab%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%b8%e4%bc%9a%e3%81%84%e3%81%ab')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9120059-840x630.jpg
2026-09-13|ハマクマノミ、クマノミ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e4%bd%93%e9%a8%93%e3%83%80%e3%82%a4%e3%83%93%e3%83%b3%e3%82%b0%e3%81%a7%e6%b5%b7%e3%81%b8')}|大崎ハナゴイリーフ/ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/GOPR3248-720x630.jpg
2026-09-14|チンアナゴ、スカシテンジクダイ、ケラマハナダイ、フタイロハナゴイ|TAK||{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%86%e3%82%ab%e3%83%a1%e3%81%ae%e3%82%b3%e3%83%a9%e3%83%9c')}|竹富島ミドルブック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9140005-840x630.jpg
2026-09-14|クロスジスカシテンジクダイ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%86%e3%82%ab%e3%83%a1%e3%81%ae%e3%82%b3%e3%83%a9%e3%83%9c')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9140021-840x630.jpg
2026-09-14|マンタ、ホソカマス、アオウミガメ|ISG_W|manta|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%86%e3%82%ab%e3%83%a1%e3%81%ae%e3%82%b3%e3%83%a9%e3%83%9c')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9140037-840x630.jpg
2026-09-15|スカシテンジクダイ、ミナミホタテウミヘビ|TAK||{PN}|{pn('%e7%a0%82%e5%9c%b0%e3%81%ab%e6%bd%9c%e3%82%80%e3%83%9b%e3%82%bf%e3%83%86%e3%82%a6%e3%83%9f%e3%83%98%e3%83%93')}|竹富島ブラックパール南|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/DJI_20260915094815_0014_D-1119x630.jpg
2026-09-15|アオウミガメ、アカマツカサ、ハナゴンベ、ナデシコカクレエビ|KUR||{PN}|{pn('%e7%a0%82%e5%9c%b0%e3%81%ab%e6%bd%9c%e3%82%80%e3%83%9b%e3%82%bf%e3%83%86%e3%82%a6%e3%83%9f%e3%83%98%e3%83%93')}|黒島タートルリーフ/V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/DJI_20260915114341_0028_D-1119x630.jpg
2026-09-16|アカククリ、キンメモドキ、カクレクマノミ|ISG_W|osaki|{PN}|{pn('%e3%82%ad%e3%83%b3%e3%83%a1%e3%83%a2%e3%83%89%e3%82%ad%e3%81%8c%e5%a2%97%e6%ae%96%e4%b8%ad%ef%bc%81')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9160080-840x630.jpg
2026-09-16|アカネハナゴイ、キンギョハナダイ、ハナゴイ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%82%ad%e3%83%b3%e3%83%a1%e3%83%a2%e3%83%89%e3%82%ad%e3%81%8c%e5%a2%97%e6%ae%96%e4%b8%ad%ef%bc%81')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9160111-840x630.jpg
2026-09-16|セジロクマノミ、オオアカホシサンゴガニ、アオウミガメ|ISG_E|miyarabay|{PN}|{pn('%e3%82%ad%e3%83%b3%e3%83%a1%e3%83%a2%e3%83%89%e3%82%ad%e3%81%8c%e5%a2%97%e6%ae%96%e4%b8%ad%ef%bc%81')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9160132-840x630.jpg
2026-09-17|アオウミガメ|ISG_W|osaki|{PN}|{pn('%e7%a7%8b%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%82%b7%e3%83%bc%e3%82%ba%e3%83%b3%e3%81%b8')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9170004-840x630.jpg
2026-09-17|マンタ|ISG_W|manta|{PN}|{pn('%e7%a7%8b%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%82%b7%e3%83%bc%e3%82%ba%e3%83%b3%e3%81%b8')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9170015-840x630.jpg
2026-09-18|ユビエダハマサンゴ、アカネハナゴイ、クマノミ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e5%84%aa%e9%9b%85%e3%81%ab%e6%b3%b3%e3%81%90%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e8%88%9e')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9180001-840x630.jpg
2026-09-18|マンタ|ISG_W|manta|{PN}|{pn('%e5%84%aa%e9%9b%85%e3%81%ab%e6%b3%b3%e3%81%90%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e8%88%9e')}|川平石崎マンタシティ（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/DJI_20260918125110_0005_D-840x630.jpg
2026-09-19|アカククリ、ツバメウオ、チンアナゴ、ハナヒゲウツボ|ISG_W|osaki|{PN}|{pn('%e9%80%a3%e6%97%a5%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%ef%bd%9e')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9190013-473x630.jpg
2026-09-19|マンタ、ホソカマス|ISG_W|manta|{PN}|{pn('%e9%80%a3%e6%97%a5%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%ef%bd%9e')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9190008-840x630.jpg
2026-09-19|イロブダイ|TAK||{PN}|{pn('%e9%80%a3%e6%97%a5%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%ef%bd%9e')}|竹富島シャークホーム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9190019-840x630.jpg
2026-09-20|スカシテンジクダイ、ケラマハナダイ、カシワハナダイ、キンギョハナダイ、アカネハナゴイ、フタイロハナゴイ、ヨスジフエダイ|TAK||{PN}|{pn('%e8%9b%8d%e5%85%89%e3%83%96%e3%83%ab%e3%83%bc%e3%81%ae%e3%82%af%e3%83%9e%e3%82%b5%e3%82%b5%e3%83%8f%e3%83%8a%e3%83%a0%e3%83%ad%e3%81%9f%e3%81%a1')}|竹富島ミドルブック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/DJI_20260920100328_0014_D-840x630.jpg
2026-09-20|クマササハナムロ、アオウミガメ、タイマイ、ハナゴンベ|KUR||{PN}|{pn('%e8%9b%8d%e5%85%89%e3%83%96%e3%83%ab%e3%83%bc%e3%81%ae%e3%82%af%e3%83%9e%e3%82%b5%e3%82%b5%e3%83%8f%e3%83%8a%e3%83%a0%e3%83%ad%e3%81%9f%e3%81%a1')}|黒島タートルリーフ/V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/DJI_20260920134554_0037_D-840x630.jpg
2026-09-21|グルクン、イソマグロ|TAK||{PN}|{pn('%e9%b9%bf%e3%83%8e%e5%b7%9d%e3%83%9e%e3%83%b3%e3%82%bf')}|竹富島トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9210002-840x630.jpg
2026-09-21|ウメイロモドキ、ハナゴイ、カスミチョウチョウウオ、ネムリブカ|IRI||{PN}|{pn('%e9%b9%bf%e3%83%8e%e5%b7%9d%e3%83%9e%e3%83%b3%e3%82%bf')}|西表島鹿ノ川 落水|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/DJI_20260921113311_0030_D-840x630.jpg
2026-09-21|マンタ|IRI||{PN}|{pn('%e9%b9%bf%e3%83%8e%e5%b7%9d%e3%83%9e%e3%83%b3%e3%82%bf')}|西表島鹿ノ川 中ノ瀬|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/GOPR3493-551x630.jpg
2026-09-22|アカククリ、キンメモドキ、ヤッコエイ|ISG_W|osaki|{PN}|{pn('%e3%82%b7%e3%83%ab%e3%83%90%e3%83%bc%e3%82%a6%e3%82%a3%e3%83%bc%e3%82%af%e7%9c%9f%e3%81%a3%e5%8f%aa%e4%b8%ad%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9220014-840x630.jpg
2026-09-22|アカネハナゴイ、キンギョハナダイ、コブシメ|ISG_W|osaki|{PN}|{pn('%e3%82%b7%e3%83%ab%e3%83%90%e3%83%bc%e3%82%a6%e3%82%a3%e3%83%bc%e3%82%af%e7%9c%9f%e3%81%a3%e5%8f%aa%e4%b8%ad%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9220048-840x630.jpg
2026-09-22|マンタ|ISG_W|manta|{PN}|{pn('%e3%82%b7%e3%83%ab%e3%83%90%e3%83%bc%e3%82%a6%e3%82%a3%e3%83%bc%e3%82%af%e7%9c%9f%e3%81%a3%e5%8f%aa%e4%b8%ad%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9220071-840x630.jpg
2026-09-23|スミレナガハナダイ、ニチリンダテハゼ、モンハナシャコ、ハマクマノミ、キンギョハナダイ|ISG_W|osaki|{PN}|{pn('%e3%82%b7%e3%83%ab%e3%83%90%e3%83%bc%e3%82%a6%e3%82%a3%e3%83%bc%e3%82%af%e6%9c%80%e7%b5%82%e6%97%a5')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9230018-840x630.jpg
2026-09-23|アオウミガメ|ISG_W|manta|{PN}|{pn('%e3%82%b7%e3%83%ab%e3%83%90%e3%83%bc%e3%82%a6%e3%82%a3%e3%83%bc%e3%82%af%e6%9c%80%e7%b5%82%e6%97%a5')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9230025-840x630.jpg
2026-09-23|デバスズメダイ|ISG_W|nagurabay|{PN}|{pn('%e3%82%b7%e3%83%ab%e3%83%90%e3%83%bc%e3%82%a6%e3%82%a3%e3%83%bc%e3%82%af%e6%9c%80%e7%b5%82%e6%97%a5')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9230047-840x630.jpg
2026-09-24|アオウミガメ、ゴマチョウチョウウオ|ISG_E|miyarabay|{PN}|{pn('%e3%82%ab%e3%83%9e%e3%82%b9%e3%81%8b%e3%82%89%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf')}|宮良ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9240009-840x630.jpg
2026-09-24|ハタタテハゼ、クマノミ、カクレクマノミ|ISG_E||{PN}|{pn('%e3%82%ab%e3%83%9e%e3%82%b9%e3%81%8b%e3%82%89%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9240021-840x630.jpg
2026-09-24|マンタ、タイワンカマス|ISG_W|manta|{PN}|{pn('%e3%82%ab%e3%83%9e%e3%82%b9%e3%81%8b%e3%82%89%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9240079-840x630.jpg
2026-09-25|アカククリ、キンメモドキ、カクレクマノミ|ISG_W|osaki|{PN}|{pn('%e3%83%80%e3%82%a4%e3%83%96%e3%82%bf%e3%82%a4%e3%83%a0%e3%82%82%e5%be%8c%e5%8d%8a%e3%81%ab')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9250008-473x630.jpg
2026-09-25|アカネハナゴイ、キンギョハナダイ、アオウミガメ、ハマクマノミ|ISG_W|osaki|{PN}|{pn('%e3%83%80%e3%82%a4%e3%83%96%e3%82%bf%e3%82%a4%e3%83%a0%e3%82%82%e5%be%8c%e5%8d%8a%e3%81%ab')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/DJI_20260925110539_0016_D-840x630.jpg
2026-09-25|タイワンカマス、マンタ|ISG_W|manta|{PN}|{pn('%e3%83%80%e3%82%a4%e3%83%96%e3%82%bf%e3%82%a4%e3%83%a0%e3%82%82%e5%be%8c%e5%8d%8a%e3%81%ab')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9250042-840x630.jpg
2026-09-26|モンハナシャコ|ISG_W|osaki|{PN}|{pn('%e9%80%a3%e6%97%a5%e3%81%aemantaday')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9260007-840x630.jpg
2026-09-26|マンタ|ISG_W|manta|{PN}|{pn('%e9%80%a3%e6%97%a5%e3%81%aemantaday')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9260024-840x630.jpg
2026-09-26|クロスジスカシテンジクダイ、キンメモドキ、マンタ|ISG_W|yarabuzaki|{PN}|{pn('%e9%80%a3%e6%97%a5%e3%81%aemantaday')}|ヤラブ崎コーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/DJI_20260926131339_0049_D-840x630.jpg
2026-09-27|バラクーダ、グルクン、イソマグロ|TAK||{PN}|{pn('%e5%a4%a7%e7%89%a9%e7%8b%99%e3%81%84%e3%81%a7')}|竹富島トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9270001-840x630.jpg
2026-09-27|ネムリブカ|KUR||{PN}|{pn('%e5%a4%a7%e7%89%a9%e7%8b%99%e3%81%84%e3%81%a7')}|黒島イーストキャニオン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9270028-473x630.jpg
2026-09-27|ノコギリダイ、クマササハナムロ、イソマグロ|PNR||{PN}|{pn('%e5%a4%a7%e7%89%a9%e7%8b%99%e3%81%84%e3%81%a7')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9270052-840x630.jpg
2026-09-28|ナカモトイロワケハゼ|ISG_W|osaki|{PN}|{pn('%e3%82%a6%e3%83%9f%e3%82%ac%e3%83%a1%ef%bc%86%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e3%82%b3%e3%83%a9%e3%83%9c%ef%bc%81')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9280019-840x630.jpg
2026-09-28|カミソリウオ|ISG_W|osaki|{PN}|{pn('%e3%82%a6%e3%83%9f%e3%82%ac%e3%83%a1%ef%bc%86%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e3%82%b3%e3%83%a9%e3%83%9c%ef%bc%81')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9280059-840x630.jpg
2026-09-28|マンタ、ウミガメ|ISG_W|manta|{PN}|{pn('%e3%82%a6%e3%83%9f%e3%82%ac%e3%83%a1%ef%bc%86%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e3%82%b3%e3%83%a9%e3%83%9c%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9280096-840x630.jpg
2026-09-29|デバスズメダイ、クマノミ、ハマクマノミ、ニセアカホシカクレエビ|TAK||{PN}|{pn('2%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e3%82%a2%e3%82%b0%e3%83%ac%e3%83%83%e3%82%b7%e3%83%96%e3%81%ab')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/DJI_20260929094355_0027_D-1119x630.jpg
2026-09-29|アオウミガメ、ハナゴイ、アカネハナゴイ、キンギョハナダイ|ISG_W|osaki|{PN}|{pn('2%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e3%82%a2%e3%82%b0%e3%83%ac%e3%83%83%e3%82%b7%e3%83%96%e3%81%ab')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9290033-473x630.jpg
2026-09-29|マンタ|ISG_W|manta|{PN}|{pn('2%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e3%82%a2%e3%82%b0%e3%83%ac%e3%83%83%e3%82%b7%e3%83%96%e3%81%ab')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9290043-473x630.jpg
2026-09-30|ナカモトイロワケハゼ、カミソリウオ|ISG_W|osaki|{PN}|{pn('%e3%82%ad%e3%83%a7%e3%83%ad%e3%82%ad%e3%83%a7%e3%83%ad%e3%81%a8%e5%bd%93%e3%81%9f%e3%82%8a%e3%82%92%e8%a6%8b%e6%b8%a1%e3%81%97%e3%81%a6')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/09/P9300006-840x630.jpg
2026-10-01|ノコギリダイ、オオアカホシサンゴガニ、カスリフサカサゴ|PNR||{PN}|{pn('%e6%9c%80%e5%8d%97%e7%ab%af%e6%b3%a2%e7%85%a7%e9%96%93%e5%b3%b6')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261001114836_0007_D-840x630.jpg
2026-10-01|ユメウメイロ、クマノミ|HTR||{PN}|{pn('%e6%9c%80%e5%8d%97%e7%ab%af%e6%b3%a2%e7%85%a7%e9%96%93%e5%b3%b6')}|波照間島アザミの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/LINE_ALBUM_20261001_261001_8-840x630.jpg
2026-10-01|カシワハナダイ|HTR||{PN}|{pn('%e6%9c%80%e5%8d%97%e7%ab%af%e6%b3%a2%e7%85%a7%e9%96%93%e5%b3%b6')}|波照間島イーストキャニオン|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261001143119_0038_D-473x630.jpg
2026-10-02|アオウミガメ、カクレクマノミ、チンアナゴ|ISG_W|osaki|{PN}|{pn('%e3%82%ad%e3%83%a3%e3%83%99%e3%83%84%e3%81%bf%e3%81%9f%e3%81%84%e3%81%aa')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA020017-840x630.jpg
2026-10-02|リュウキュウキッカサンゴ|ISG_W|ogamizaki|{PN}|{pn('%e3%82%ad%e3%83%a3%e3%83%99%e3%83%84%e3%81%bf%e3%81%9f%e3%81%84%e3%81%aa')}|御神崎コーラルウエーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261002105633_0008_D-1-473x630.jpg
2026-10-02|クマノミ|ISG_W|manta|{PN}|{pn('%e3%82%ad%e3%83%a3%e3%83%99%e3%83%84%e3%81%bf%e3%81%9f%e3%81%84%e3%81%aa')}|川平石崎マンタスタジアム|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA020039-840x630.jpg
2026-10-03|ハナゴンベ、ナデシコカクレエビ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%81%ae%e6%b5%b7%e3%81%ab')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA030006-840x630.jpg
2026-10-03|アオウミガメ、クマノミ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%81%ae%e6%b5%b7%e3%81%ab')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA030018-840x630.jpg
2026-10-03|アカマツカサ、カノコイセエビ、モンツキカエルウオ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%81%ae%e6%b5%b7%e3%81%ab')}|黒島仲本ケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA030067-473x630.jpg
2026-10-04|アカククリ、カミソリウオ|ISG_W|osaki|{PN}|{pn('100%e3%83%80%e3%82%a4%e3%83%96%e8%a8%98%e5%bf%b5')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA040006-840x630.jpg
2026-10-04|アオウミガメ、アカネハナゴイ、ハナゴイ、キンギョハナダイ、クマノミ、ハマクマノミ|ISG_W|osaki|{PN}|{pn('100%e3%83%80%e3%82%a4%e3%83%96%e8%a8%98%e5%bf%b5')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261004110244_0020_D-840x630.jpg
2026-10-04|マンタ|ISG_W|manta|{PN}|{pn('100%e3%83%80%e3%82%a4%e3%83%96%e8%a8%98%e5%bf%b5')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA040074-840x630.jpg
2026-10-05|グルクン、アオウミガメ|ISG_E|miyarabay|{PN}|{pn('%e6%9d%b1%e6%b5%b7%e5%b2%b8%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%ae%e6%b5%b7%e3%81%b8')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA050003-840x630.jpg
2026-10-06|グルクン|ISG_E||{PN}|{pn('%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%81%8f%e6%9d%b1%e6%b5%b7%e5%b2%b8%e3%81%b8')}|釜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261006110926_0007_D-840x630.jpg
2026-10-06|クマノミ、セジロクマノミ、ハナビラクマノミ|ISG_E||{PN}|{pn('%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%81%8f%e6%9d%b1%e6%b5%b7%e5%b2%b8%e3%81%b8')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA060038-840x630.jpg
2026-10-07|アオサンゴ、マダラエイ、オニカサゴ|ISG_E|miyarabay|{PN}|{pn('%e3%81%a7%e3%81%a3%e3%81%8b%e3%81%84%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4')}|宮良湾ハマクマノミ城|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261007093359_0005_D-840x630.jpg
2026-10-07|グルクン、ハナゴイ、カスミチョウチョウウオ|ISG_E|miyarabay|{PN}|{pn('%e3%81%a7%e3%81%a3%e3%81%8b%e3%81%84%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA070034-840x630.jpg
2026-10-07|カクレクマノミ、クマノミ、ハマクマノミ|ISG_E||{PN}|{pn('%e3%81%a7%e3%81%a3%e3%81%8b%e3%81%84%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA070040-840x630.jpg
2026-10-08|コモンシコロサンゴ、ヨスジフエダイ、デバスズメダイ、グルクン|TAK||{PN}|{pn('%e3%82%b0%e3%83%ab%e3%82%af%e3%83%b3%e3%81%8c%e3%83%af%e3%82%b7%e3%83%a3%e3%83%af%e3%82%b7%e3%83%a3%e3%81%ab')}|竹富島ジャガイモの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261008125633_0008_D-840x630.jpg
2026-10-08|ニセゴイシウツボ|TAK||{PN}|{pn('%e3%82%b0%e3%83%ab%e3%82%af%e3%83%b3%e3%81%8c%e3%83%af%e3%82%b7%e3%83%a3%e3%83%af%e3%82%b7%e3%83%a3%e3%81%ab')}|竹富島ミドルブック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA080024-840x630.jpg
2026-10-09|ネムリブカ、ハナヒゲウツボ|ISG_W|osaki|{PN}|{pn('%e6%b0%b4%e5%ba%95%e3%81%ab%e5%a4%a7%e3%81%8d%e3%81%aa%e3%83%9b%e3%83%af%e3%82%a4%e3%83%88%e3%83%83%e3%83%81%e3%83%83%e3%83%97')}|大崎ウミカラマツの根（浅場）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA090002-840x630.jpg
2026-10-09|アカククリ、ハマクマノミ、ハタタテハゼ|ISG_W|osaki|{PN}|{pn('%e6%b0%b4%e5%ba%95%e3%81%ab%e5%a4%a7%e3%81%8d%e3%81%aa%e3%83%9b%e3%83%af%e3%82%a4%e3%83%88%e3%83%83%e3%83%81%e3%83%83%e3%83%97')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA090048-840x630.jpg
2026-10-09|キンギョハナダイ、アカネハナゴイ、ハナゴイ、ユビエダハマサンゴ、アオウミガメ、ヤッコエイ、モンハナシャコ|ISG_W|osaki|{PN}|{pn('%e6%b0%b4%e5%ba%95%e3%81%ab%e5%a4%a7%e3%81%8d%e3%81%aa%e3%83%9b%e3%83%af%e3%82%a4%e3%83%88%e3%83%83%e3%83%81%e3%83%83%e3%83%97')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA090021-840x630.jpg
2026-10-10|ユビエダハマサンゴ、イロブダイ、ハナミノカサゴ、ニチリンダテハゼ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e5%a4%a7%e5%b4%8e%e3%81%ae%e6%b5%b7%e3%81%b8')}|大崎ハナゴイリーフ/ドロップ/カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA100006-840x630.jpg
2026-10-11|ケラマハナダイ、ヤシャハゼ、ナンヨウハギ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e3%81%ae%e7%99%92%e3%81%97')}|竹富島ミドルブック/トンガリの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261011093600_0011_D-840x630.jpg
2026-10-11|グルクン、ウメイロモドキ|TAK||{PN}|{pn('%e7%ab%b9%e5%af%8c%e3%81%ae%e7%99%92%e3%81%97')}|竹富島トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261011132734_0041_D-840x630.jpg
2026-10-12|スカシテンジクダイ|TAK||{PN}|{pn('%e3%82%84%e3%81%99%e3%82%89%e3%81%8e%e3%81%ae')}|竹富島やすらぎ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261012092940_0010_D-840x630.jpg
2026-10-13|アカネハナゴイ、キンギョハナダイ|ISG_W|osaki|{PN}|{pn('%e9%8c%a6%e9%a2%a8%e6%9d%a5%e5%9d%8a%e2%99%a1')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261013095816_0007_D-840x630.jpg
2026-10-13|アカククリ、キンメモドキ、ハナヒゲウツボ、ヤシャハゼ、ヒレナガネジリンボウ|ISG_W|osaki|{PN}|{pn('%e9%8c%a6%e9%a2%a8%e6%9d%a5%e5%9d%8a%e2%99%a1')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261013113953_0013_D-840x630.jpg
2026-10-13|テングカワハギ|ISG_W|nagurabay|{PN}|{pn('%e9%8c%a6%e9%a2%a8%e6%9d%a5%e5%9d%8a%e2%99%a1')}|名蔵湾ジュエルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261013141117_0024_D-840x630.jpg
2026-10-14|アオウミガメ、ハナゴイ、グルクン、ハマクマノミ、ナデシコカクレエビ|ISG_E|miyarabay|{PN}|{pn('%e5%ae%ae%e8%89%af%e3%81%ae%e6%b5%b7%e3%81%a7')}|宮良湾ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA140038-840x630.jpg
2026-10-14|コブシメ、カスミチョウチョウウオ、グルクン、セジロクマノミ|ISG_E|miyarabay|{PN}|{pn('%e5%ae%ae%e8%89%af%e3%81%ae%e6%b5%b7%e3%81%a7')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA140053-840x630.jpg
2026-10-15|アオウミガメ、カクレクマノミ、ハナビラクマノミ、ハマクマノミ、チンアナゴ|ISG_W|osaki|{PN}|{pn('%e6%a5%b5%e4%b8%8a%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ab')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA150004-840x630.jpg
2026-10-15|ツバメウオ、アカククリ、アカマツカサ|ISG_W|osaki|{PN}|{pn('%e6%a5%b5%e4%b8%8a%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ab')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA150016-840x630.jpg
2026-10-15|コモンシコロサンゴ|ISG_W|nagurabay|{PN}|{pn('%e6%a5%b5%e4%b8%8a%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ab')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261015143647_0050_D-840x630.jpg
2026-12-07|ハナゴイ、クマノミ|ISG_W|osaki|{PN}|{pn('%e6%b0%b4%e9%9d%a2%e3%81%a8%e6%b0%b4%e4%b8%ad%e3%81%a7')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC070012-840x630.jpg
2026-12-07|マンタ|ISG_W|manta|{PN}|{pn('%e6%b0%b4%e9%9d%a2%e3%81%a8%e6%b0%b4%e4%b8%ad%e3%81%a7')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/DJI_20261207100246_0012_D-840x630.jpg
2026-12-08|アオウミガメ、チンアナゴ、モンハナシャコ|ISG_W|osaki|{PN}|{pn('%e8%a8%884%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ab')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC080003-840x630.jpg
2026-12-08|マンタ|ISG_W|manta|{PN}|{pn('%e8%a8%884%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ab')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC080038-840x630.jpg
2026-12-09|イソギンチャクエビ、シボリキンチャクフグ|KUR||{PN}|{pn('%e3%83%92%e3%83%bc%e3%83%aa%e3%83%b3%e3%82%b0%e3%82%b9%e3%83%9d%e3%83%83%e3%83%88')}|黒島ホワイトベース|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/DJI_20261209092407_0005_D-840x630.jpg
2026-12-09|カスミチョウチョウウオ|KUR||{PN}|{pn('%e3%83%92%e3%83%bc%e3%83%aa%e3%83%b3%e3%82%b0%e3%82%b9%e3%83%9d%e3%83%83%e3%83%88')}|黒島カメパラ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC090034-840x630.jpg
2026-12-09|ネムリブカ、ツムブリ、マンタ|PNR||{PN}|{pn('%e3%83%92%e3%83%bc%e3%83%aa%e3%83%b3%e3%82%b0%e3%82%b9%e3%83%9d%e3%83%83%e3%83%88')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC090062-840x630.jpg
2026-12-10|メガネモチノウオ、モンツキカエルウオ、アオウミガメ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%81%ae')}|黒島カメパラ（浅場）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC100018-840x630.jpg
2026-12-12|ロクセンスズメダイ、ハマクマノミ、クマノミ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e4%ba%ba%e7%94%9f%e5%88%9d%e3%81%ae%e6%b0%b4%e4%b8%ad%e4%b8%96%e7%95%8c')}|大崎ハナゴイリーフ（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/GOPR5021-551x630.jpg
2026-12-13|マンタ|ISG_W|manta|{PN}|{pn('%e3%83%89%e8%bf%ab%e5%8a%9b%e3%81%aa%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e8%a8%884%e6%9e%9a')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC130098r-840x630.jpg
2026-11-30|マンタ|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e4%bc%91%e6%81%af%e4%b8%ad%e3%81%ab%e6%b0%b4%e9%9d%a2%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB300012-840x630.jpg
2026-11-30|ウメイロモドキ、ナデシコカクレエビ|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e4%bc%91%e6%81%af%e4%b8%ad%e3%81%ab%e6%b0%b4%e9%9d%a2%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB300067-473x630.jpg
2026-11-30|デバスズメダイ、カクレクマノミ、テングカワハギ|TAK||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e4%bc%91%e6%81%af%e4%b8%ad%e3%81%ab%e6%b0%b4%e9%9d%a2%e3%83%9e%e3%83%b3%e3%82%bf')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/DJI_20261130142110_0092_D-840x630.jpg
2026-12-06|グルクン|TAK||{PN}|{pn('%e6%b5%b7%e5%ba%95%e3%81%8b%e3%82%89%e6%b9%a7%e3%81%8d%e5%87%ba%e3%82%8b%e6%b8%a9%e6%b3%89')}|竹富島海底温泉（浅場）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC060003-473x630.jpg
2026-12-06|コモンシコロサンゴ、クロオビアトヒキテンジクダイ、ハナミノカサゴ、カクレクマノミ、クマノミ、ハマクマノミ|TAK||{PN}|{pn('%e6%b5%b7%e5%ba%95%e3%81%8b%e3%82%89%e6%b9%a7%e3%81%8d%e5%87%ba%e3%82%8b%e6%b8%a9%e6%b3%89')}|竹富島ジャガリコ（浅場）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC060028-840x630.jpg
2026-12-04|アオウミガメ|KUR||{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ae%e6%a5%bd%e5%9c%92%e3%81%a7%e7%99%92%e3%81%97%e3%83%80%e3%82%a4%e3%83%96')}|黒島カメパラ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC040016-840x630.jpg
2026-12-04|ハマクマノミ、アカホシカニダマシ|KUR||{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ae%e6%a5%bd%e5%9c%92%e3%81%a7%e7%99%92%e3%81%97%e3%83%80%e3%82%a4%e3%83%96')}|黒島マンタランチ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC040029-840x630.jpg
2026-12-04|ユビエダハマサンゴ、デバスズメダイ、ネッタイスズメダイ、モンツキスズメダイ、アカネハナゴイ、ネッタイミノカサゴ、アカククリ|ISG_W|nagurabay|{PN}|{pn('%e3%82%b5%e3%83%b3%e3%82%b4%e3%81%ae%e6%a5%bd%e5%9c%92%e3%81%a7%e7%99%92%e3%81%97%e3%83%80%e3%82%a4%e3%83%96')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC040062-840x630.jpg
2026-12-03|スカシテンジクダイ、ミナミホタテウミヘビ|TAK||{PN}|{pn('%e3%82%b9%e3%83%bc%e3%83%91%e3%83%bc%e3%83%96%e3%83%ab%e3%83%bc%ef%bc%86%e5%a4%a7%e7%89%a9%ef%bc%81')}|竹富島ミドルブック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/DJI_20261203085552_0024_D-840x630.jpg
2026-12-03|バラクーダ、イソマグロ|TAK||{PN}|{pn('%e3%82%b9%e3%83%bc%e3%83%91%e3%83%bc%e3%83%96%e3%83%ab%e3%83%bc%ef%bc%86%e5%a4%a7%e7%89%a9%ef%bc%81')}|竹富島トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC030031-840x630.jpg
2026-12-03|コモンシコロサンゴ、デバスズメダイ|TAK||{PN}|{pn('%e3%82%b9%e3%83%bc%e3%83%91%e3%83%bc%e3%83%96%e3%83%ab%e3%83%bc%ef%bc%86%e5%a4%a7%e7%89%a9%ef%bc%81')}|竹富島ジャガリコ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC030079-840x630.jpg
2026-12-02|ユビエダハマサンゴ、ハナゴイ、キンギョハナダイ、シコクスズメダイ、アサドスズメダイ、アオウミガメ、クマノミ|ISG_W|osaki|{PN}|{pn('%e5%8f%8d%e5%89%87%e7%b4%9a%e3%81%ab%e5%8f%af%e6%84%9b%e3%81%84%e4%bb%95%e8%8d%89%e3%81%ae')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC020023-840x630.jpg
2026-12-02|アオウミガメ|ISG_W|ogamizaki|{PN}|{pn('%e5%8f%8d%e5%89%87%e7%b4%9a%e3%81%ab%e5%8f%af%e6%84%9b%e3%81%84%e4%bb%95%e8%8d%89%e3%81%ae')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC020065-473x630.jpg
2026-12-02|タイワンカマス|ISG_W|manta|{PN}|{pn('%e5%8f%8d%e5%89%87%e7%b4%9a%e3%81%ab%e5%8f%af%e6%84%9b%e3%81%84%e4%bb%95%e8%8d%89%e3%81%ae')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC020073-840x630.jpg
2026-12-01|キンギョハナダイ、アカネハナゴイ、アオウミガメ、クマノミ|ISG_W|osaki|{PN}|{pn('%e4%bb%8a%e5%b9%b4%e3%82%82%e3%81%82%e3%81%a3%e3%81%a8%e3%81%84%e3%81%86%e9%96%93%e3%81%ab12%e6%9c%88%ef%bd%9e')}|大崎ウミカラマツの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/DJI_20261201092303_0007_D-884x630.jpg
2026-12-01|アカククリ、キンメモドキ、クロスジスカシテンジクダイ、ハナヒゲウツボ|ISG_W|osaki|{PN}|{pn('%e4%bb%8a%e5%b9%b4%e3%82%82%e3%81%82%e3%81%a3%e3%81%a8%e3%81%84%e3%81%86%e9%96%93%e3%81%ab12%e6%9c%88%ef%bd%9e')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/DJI_20261201103124_0014_D-840x630.jpg
2026-12-01|セジロクマノミ|ISG_E||{PN}|{pn('%e4%bb%8a%e5%b9%b4%e3%82%82%e3%81%82%e3%81%a3%e3%81%a8%e3%81%84%e3%81%86%e9%96%93%e3%81%ab12%e6%9c%88%ef%bd%9e')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/12/PC010080-473x630.jpg
2026-11-19|イシガキカエルウオ|ISG_E||{PN}|{pn('%e4%bb%8a%e5%ad%a3%e6%9c%80%e5%bc%b7%e5%af%92%e6%b3%a2%e8%a5%b2%e6%9d%a5')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB190009-840x630.jpg
2026-11-19|ホソエダナガレハナサンゴ、ナデシコカクレエビ、ハマクマノミ|ISG_E|miyarabay|{PN}|{pn('%e4%bb%8a%e5%ad%a3%e6%9c%80%e5%bc%b7%e5%af%92%e6%b3%a2%e8%a5%b2%e6%9d%a5')}|宮良湾ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB190032-840x630.jpg
2026-11-19|グルクン、アカホシカニダマシ、アオウミガメ|ISG_E|miyarabay|{PN}|{pn('%e4%bb%8a%e5%ad%a3%e6%9c%80%e5%bc%b7%e5%af%92%e6%b3%a2%e8%a5%b2%e6%9d%a5')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB190058-840x630.jpg
2026-11-18|マンタ|ISG_W|manta|{PN}|{pn('%e8%b2%b8%e3%81%97%e5%88%87%e3%82%8a%e7%8a%b6%e6%85%8b%e3%81%a7%e3%83%9e%e3%83%b3%e3%82%bf%e3%82%a6%e3%82%a9%e3%83%83%e3%83%81%e3%83%b3%e3%82%b0%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB180014-840x630.jpg
2026-11-18|マンタ|ISG_W|manta|{PN}|{pn('%e8%b2%b8%e3%81%97%e5%88%87%e3%82%8a%e7%8a%b6%e6%85%8b%e3%81%a7%e3%83%9e%e3%83%b3%e3%82%bf%e3%82%a6%e3%82%a9%e3%83%83%e3%83%81%e3%83%b3%e3%82%b0%ef%bc%81')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB180035-840x630.jpg
2026-11-17|ハタタテダイ、アカククリ、ネオンテンジクダイ、クロオビアトヒキテンジクダイ|ISG_W|nagurabay|{PN}|{pn('%e3%83%8b%e3%83%a5%e3%83%bc%e3%83%9d%e3%82%a4%e3%83%b3%e3%83%88%ef%bd%9e%ef%bc%81')}|名蔵湾ロコローション（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB170010-840x630.jpg
2026-11-17|ナンヨウハギ、オトヒメエビ、クマノミ、アオウミガメ|KUR||{PN}|{pn('%e3%83%8b%e3%83%a5%e3%83%bc%e3%83%9d%e3%82%a4%e3%83%b3%e3%83%88%ef%bd%9e%ef%bc%81')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB170017-840x630.jpg
2026-11-16|モンツキカエルウオ|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e3%81%ab%e6%89%93%e3%81%a1%e4%bb%98%e3%81%91%e3%82%8b%e9%9b%a8%e7%b2%92')}|黒島カメパラ（浅場）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB160023-840x630.jpg
2026-11-16|ミナミハタンポ、アカククリ、アカマツカサ、ハナゴンベ|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e3%81%ab%e6%89%93%e3%81%a1%e4%bb%98%e3%81%91%e3%82%8b%e9%9b%a8%e7%b2%92')}|黒島仲本ケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB160047-840x630.jpg
2026-11-16|ハナゴイ、グルクン、ヒレグロコショウダイ、アヤコショウダイ|PNR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e3%81%ab%e6%89%93%e3%81%a1%e4%bb%98%e3%81%91%e3%82%8b%e9%9b%a8%e7%b2%92')}|新城島ビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB160066-840x630.jpg
2026-11-15|アカマツカサ、アオギハゼ、ツバメタナバタウオ、クマノミ|ISG_E||{PN}|{pn('%e3%82%b9%e3%82%b3%e3%83%bc%e3%83%b3%e3%81%a8%e6%8a%9c%e3%81%91%e3%82%8b%e9%9d%92%e3%81%84%e6%b5%b7%e3%81%ab%e3%81%af')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB150014-840x630.jpg
2026-11-15|ウメイロモドキ、ニセタカサゴ、イッセンタカサゴ、クマササハナムロ、グルクン、カスミチョウチョウウオ、アオウミガメ|ISG_E|miyarabay|{PN}|{pn('%e3%82%b9%e3%82%b3%e3%83%bc%e3%83%b3%e3%81%a8%e6%8a%9c%e3%81%91%e3%82%8b%e9%9d%92%e3%81%84%e6%b5%b7%e3%81%ab%e3%81%af')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB150027-840x630.jpg
2026-11-14|アカネハナゴイ、ハナゴイ、キンギョハナダイ、アオウミガメ、ハマクマノミ|ISG_W|osaki|{PN}|{pn('3%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e3%83%9b%e3%83%90%e3%83%aa%e3%83%b3%e3%82%b0')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB140083-840x630.jpg
2026-11-14|アカククリ、ツバメウオ、ハナヒゲウツボ、カミソリウオ、カクレクマノミ|ISG_W|osaki|{PN}|{pn('3%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e3%83%9b%e3%83%90%e3%83%aa%e3%83%b3%e3%82%b0')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB140039-840x630.jpg
2026-11-14|マンタ|ISG_W|manta|{PN}|{pn('3%e6%9e%9a%e3%81%ae%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%8c%e3%83%9b%e3%83%90%e3%83%aa%e3%83%b3%e3%82%b0')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB140081-840x630.jpg
2026-11-12|アオウミガメ、カクレクマノミ|ISG_W|osaki|{PN}|{pn('%e3%82%a6%e3%83%8d%e3%83%aa%e3%81%a7%e3%82%82%e3%83%9e%e3%83%b3%e3%82%bf')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB120020-473x630.jpg
2026-11-12|マンタ|ISG_W|manta|{PN}|{pn('%e3%82%a6%e3%83%8d%e3%83%aa%e3%81%a7%e3%82%82%e3%83%9e%e3%83%b3%e3%82%bf')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB120056-840x630.jpg
2026-11-12|クマノミ|ISG_E||{PN}|{pn('%e3%82%a6%e3%83%8d%e3%83%aa%e3%81%a7%e3%82%82%e3%83%9e%e3%83%b3%e3%82%bf')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB120075-840x630.jpg
2026-11-11|ナンヨウハギ、アオウミガメ、ネムリブカ、アカマツカサ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%81%ae%e6%b5%b7')}|黒島タートルリーフ/V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB110001-840x630.jpg
2026-11-10|クマノミ、ミツボシクロスズメダイ|ISG_E||{PN}|{pn('%e5%af%92%e6%b0%97%e3%81%ab%e8%b2%a0%e3%81%91%e3%81%9a')}|桜口インリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB100006-840x630.jpg
2026-11-10|ハマクマノミ|ISG_E||{PN}|{pn('%e5%af%92%e6%b0%97%e3%81%ab%e8%b2%a0%e3%81%91%e3%81%9a')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB100029-840x630.jpg
2026-11-09|グルクン、タイマイ、アオウミガメ|ISG_E|miyarabay|{PN}|{pn('%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%82%81%e3%81%ae%e4%bb%8a%e6%97%a5%e3%81%af')}|宮良ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB090014-840x630.jpg
2026-11-09|ハマクマノミ、イソギンチャクエビ、クマノミ、カクレクマノミ|ISG_E|miyarabay|{PN}|{pn('%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%82%81%e3%81%ae%e4%bb%8a%e6%97%a5%e3%81%af')}|宮良ハマクマ城|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/DJI_20261109105158_0012_D-840x630.jpg
2026-11-09|コブシメ、アカホシカニダマシ、アオウミガメ、ツノダシ|ISG_E|miyarabay|{PN}|{pn('%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%82%81%e3%81%ae%e4%bb%8a%e6%97%a5%e3%81%af')}|宮良トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB090033-840x630.jpg
2026-11-08|アオウミガメ、ネムリブカ|KUR||{PN}|{pn('%e3%83%91%e3%83%8a%e3%83%aa%e3%81%a7%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島カメパラ（シュノーケルでも・浅場）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/DJI_20261108105423_0020_D-840x630.jpg
2026-11-08|ハナゴンベ、メガネモチノウオ、カノコイセエビ|KUR||{PN}|{pn('%e3%83%91%e3%83%8a%e3%83%aa%e3%81%a7%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB080020-840x630.jpg
2026-11-08|グルクン、マンタ|PNR||{PN}|{pn('%e3%83%91%e3%83%8a%e3%83%aa%e3%81%a7%e3%83%9e%e3%83%b3%e3%82%bf')}|パナリビッグコーナー|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/DJI_20261108130234_0086_D-840x630.jpg
2026-11-07|コモンシコロサンゴ、ハマサンゴ、ゴシキエビ、ワモンダコ、ナガレハナサンゴ、ニセアカホシカクレエビ|ISG_W|nagurabay|{PN}|{pn('%e9%a2%a8%e3%81%a4%e3%82%88')}|名蔵湾ギネス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/DJI_20261107091734_0066_D-840x630.jpg
2026-11-07|アカククリ、キンメモドキ、クマノミ|ISG_W|osaki|{PN}|{pn('%e9%a2%a8%e3%81%a4%e3%82%88')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/DJI_20261107103117_0069_D-840x630.jpg
2026-11-07|アオウミガメ、カミソリウオ|ISG_W|osaki|{PN}|{pn('%e9%a2%a8%e3%81%a4%e3%82%88')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB070038-840x630.jpg
2026-11-06|グルクン、カスミチョウチョウウオ、ノコギリダイ、サバヒー、ナンヨウハギ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%ae')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/DJI_20261106110517_0052_D-840x630.jpg
2026-11-06|ミナミハタンポ、アカマツカサ、ハナゴンベ、ヤマブキスズメダイ、ナデシコカクレエビ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%ae')}|黒島V字ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB060013-840x630.jpg
2026-11-06|アカククリ、ミナミハタンポ|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%ae')}|黒島仲本ケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB060052-840x630.jpg
2026-11-05|マダラエイ、アカネハナゴイ、キンギョハナダイ|ISG_W|osaki|{PN}|{pn('%e3%81%a9%e3%81%a9%e3%83%bc%e3%82%93%e3%81%a8%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4')}|大崎カメハウス/ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB050005-473x630.jpg
2026-11-05|アオウミガメ|ISG_W|ogamizaki|{PN}|{pn('%e3%81%a9%e3%81%a9%e3%83%bc%e3%82%93%e3%81%a8%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4')}|御神崎オープンハート|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB050051-840x630.jpg
2026-11-05|マンタ|ISG_W|manta|{PN}|{pn('%e3%81%a9%e3%81%a9%e3%83%bc%e3%82%93%e3%81%a8%e3%83%9e%e3%83%80%e3%83%a9%e3%82%a8%e3%82%a4')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB050058-840x630.jpg
2026-11-04|アカククリ、ノコギリダイ、アカヒメジ、キンメモドキ、スカシテンジクダイ、クマノミ、ハナヒゲウツボ|ISG_W|osaki|{PN}|{pn('%ef%bc%91%ef%bc%91%e6%9c%88%e3%81%aa%e3%81%ae%e3%81%ab%e3%83%9d%e3%82%ab%e3%83%9d%e3%82%ab%e9%99%bd%e6%b0%97')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB040021-840x630.jpg
2026-11-04|ユビエダハマサンゴ、シコクスズメダイ、アサドスズメダイ、オキナワスズメダイ、キンギョハナダイ、アカネハナゴイ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%ef%bc%91%ef%bc%91%e6%9c%88%e3%81%aa%e3%81%ae%e3%81%ab%e3%83%9d%e3%82%ab%e3%83%9d%e3%82%ab%e9%99%bd%e6%b0%97')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB040062-840x630.jpg
2026-11-04|コモンシコロサンゴ、デバスズメダイ、ヨスジフエダイ、ウケグチイットウダイ、クマノミ、ロクセンスズメダイ、グルクン|TAK||{PN}|{pn('%ef%bc%91%ef%bc%91%e6%9c%88%e3%81%aa%e3%81%ae%e3%81%ab%e3%83%9d%e3%82%ab%e3%83%9d%e3%82%ab%e9%99%bd%e6%b0%97')}|竹富島ジャガイモの根（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/DJI_20261104143434_0002_D-840x630.jpg
2026-11-03|アオウミガメ、カスミチョウチョウウオ、ハナゴイ、グルクン|KUR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%83%bb%e6%96%b0%e5%9f%8e%e5%b3%b6%e3%81%b8')}|黒島タートルリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB030012-840x630.jpg
2026-11-03|ノコギリダイ、ロクセンフエダイ、ミヤコテングハギ、バラフエダイ|PNR||{PN}|{pn('%e9%bb%92%e5%b3%b6%e3%83%bb%e6%96%b0%e5%9f%8e%e5%b3%b6%e3%81%b8')}|パナリビッグコーナー（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB030049-840x630.jpg
2026-11-02|アカククリ、キンメモドキ、ハナヒゲウツボ|ISG_W|osaki|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%98%e6%9e%9a%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB020009-840x630.jpg
2026-11-02|マンタ|ISG_W|manta|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%98%e6%9e%9a%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB020055-840x630.jpg
2026-11-02|オニカサゴ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%83%9e%e3%83%b3%e3%82%bf%ef%bc%98%e6%9e%9a%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81%ef%bc%81')}|大崎ハナゴイリーフ/ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB020085-840x630.jpg
2026-11-01|クマノミ、クロハコフグ|ISG_E||{PN}|{pn('%ef%bc%91%ef%bc%91%e6%9c%88%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e8%88%9e%e3%81%84')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB010007-473x630.jpg
2026-11-01|アオウミガメ、チンアナゴ|ISG_W|osaki|{PN}|{pn('%ef%bc%91%ef%bc%91%e6%9c%88%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e8%88%9e%e3%81%84')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/PB010024-473x630.jpg
2026-11-01|マンタ|ISG_W|manta|{PN}|{pn('%ef%bc%91%ef%bc%91%e6%9c%88%e3%83%9e%e3%83%b3%e3%82%bf%e3%81%ae%e8%88%9e%e3%81%84')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/11/DJI_20261101143040_0016_D-840x630.jpg
2026-10-31|ヤッコエイ、アカククリ|ISG_W|osaki|{PN}|{pn('%e3%83%8f%e3%83%ad%e3%82%a6%e3%82%a3%e3%83%bc%e3%83%b3%f0%9f%8e%83')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA310002-840x630.jpg
2026-10-31|アカネハナゴイ、キンギョハナダイ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e3%83%8f%e3%83%ad%e3%82%a6%e3%82%a3%e3%83%bc%e3%83%b3%f0%9f%8e%83')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA310049-840x630.jpg
2026-10-31|コブシメ|ISG_W|osaki|{PN}|{pn('%e3%83%8f%e3%83%ad%e3%82%a6%e3%82%a3%e3%83%bc%e3%83%b3%f0%9f%8e%83')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA310088-840x630.jpg
2026-10-28|ゴイシギンポ、ホソエダナガレハナサンゴ、ナデシコカクレエビ、ハマクマノミ|ISG_E|miyarabay|{PN}|{pn('%e6%9d%b1%e6%b5%b7%e5%b2%b8%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%ae%e6%b5%b7%e3%81%ab')}|宮良湾ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA280004-840x630.jpg
2026-10-28|アオウミガメ、シチセンベラ|ISG_E|miyarabay|{PN}|{pn('%e6%9d%b1%e6%b5%b7%e5%b2%b8%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%ae%e6%b5%b7%e3%81%ab')}|宮良湾ケーブ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA280021-840x630.jpg
2026-10-28|クマノミ、ツノダシ|ISG_E||{PN}|{pn('%e6%9d%b1%e6%b5%b7%e5%b2%b8%e3%82%a8%e3%83%aa%e3%82%a2%e3%81%ae%e6%b5%b7%e3%81%ab')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA280044-840x630.jpg
2026-10-27|クマノミ、ハマクマノミ|ISG_E||{PN}|{pn('%e5%a4%a7%e3%81%8d%e3%81%aa%e3%82%a2%e3%83%bc%e3%83%81%e3%82%84%e3%82%b1%e3%83%bc%e3%83%96')}|桜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA270003-840x630.jpg
2026-10-27|セジロノドグロベラ、ツバメウオ、アオギハゼ|ISG_E||{PN}|{pn('%e5%a4%a7%e3%81%8d%e3%81%aa%e3%82%a2%e3%83%bc%e3%83%81%e3%82%84%e3%82%b1%e3%83%bc%e3%83%96')}|釜口アウトリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA270014-840x630.jpg
2026-10-27|アオウミガメ|ISG_E|miyarabay|{PN}|{pn('%e5%a4%a7%e3%81%8d%e3%81%aa%e3%82%a2%e3%83%bc%e3%83%81%e3%82%84%e3%82%b1%e3%83%bc%e3%83%96')}|宮良湾トカキンの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA270029-741x630.jpg
2026-10-20|アオウミガメ、チンアナゴ|ISG_W|osaki|{PN}|{pn('%e5%8f%b0%e9%a2%a830%e5%8f%b7%e3%81%ae%e5%89%8d%e3%81%ab')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA200014-473x630.jpg
2026-10-20|エンマゴチ|ISG_W|nagurabay|{PN}|{pn('%e5%8f%b0%e9%a2%a830%e5%8f%b7%e3%81%ae%e5%89%8d%e3%81%ab')}|名蔵湾ロコロック|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261020110559_0015_D-840x630.jpg
2026-10-20|コモンシコロサンゴ、ヨスジフエダイ、デバスズメダイ、グルクン|TAK||{PN}|{pn('%e5%8f%b0%e9%a2%a830%e5%8f%b7%e3%81%ae%e5%89%8d%e3%81%ab')}|竹富島ジャガイモの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261020133747_0035_D-840x630.jpg
2026-10-19|キンギョハナダイ、アカネハナゴイ、ハナゴイ、ユビエダハマサンゴ、ヒレボシミノカサゴ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e6%88%bb%e3%82%8d%e3%81%86%e3%81%a8%e3%81%97%e3%81%9f%e3%81%be%e3%81%95%e3%81%ab%e3%81%9d%e3%81%ae%e6%99%82%ef%bc%81')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA190020-840x630.jpg
2026-10-19|スミレナガハナダイ、ニセゴイシウツボ、ネムリブカ|ISG_W|osaki|{PN}|{pn('%e6%88%bb%e3%82%8d%e3%81%86%e3%81%a8%e3%81%97%e3%81%9f%e3%81%be%e3%81%95%e3%81%ab%e3%81%9d%e3%81%ae%e6%99%82%ef%bc%81')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA190030-473x630.jpg
2026-10-19|マンタ|ISG_W|manta|{PN}|{pn('%e6%88%bb%e3%82%8d%e3%81%86%e3%81%a8%e3%81%97%e3%81%9f%e3%81%be%e3%81%95%e3%81%ab%e3%81%9d%e3%81%ae%e6%99%82%ef%bc%81')}|川平石崎マンタシティ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA190061-840x630.jpg
2026-10-18|ハナゴイ、グルクン、アオウミガメ、コブシメ|ISG_W|osaki|{PN}|{pn('%e6%9c%80%e9%ab%98%e3%81%ae%e3%82%b7%e3%83%a7%e3%83%bc%e3%82%bf%e3%82%a4%e3%83%a0')}|大崎ハナダイの根|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261018133129_0022_D-840x630.jpg
2026-10-18|ノコギリダイ、アカヒメジ、ハナヒゲウツボ|ISG_W|osaki|{PN}|{pn('%e6%9c%80%e9%ab%98%e3%81%ae%e3%82%b7%e3%83%a7%e3%83%bc%e3%82%bf%e3%82%a4%e3%83%a0')}|大崎アカククリの館|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA180044-840x630.jpg
2026-10-18|ミカヅキツバメウオ、マンタ|ISG_W|manta|{PN}|{pn('%e6%9c%80%e9%ab%98%e3%81%ae%e3%82%b7%e3%83%a7%e3%83%bc%e3%82%bf%e3%82%a4%e3%83%a0')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA180054-840x630.jpg
2026-10-17|ハナゴイ、エリグロギンポ、アオウミガメ|ISG_W|osaki|{PN}|{pn('%e6%82%a0%e3%80%85%e3%81%a8%e9%80%9a%e3%82%8a%e9%81%8e%e3%81%8e%e3%81%a6')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/DJI_20261017093010_0080_D-840x630.jpg
2026-10-17|クマノミ|ISG_W|osaki|{PN}|{pn('%e6%82%a0%e3%80%85%e3%81%a8%e9%80%9a%e3%82%8a%e9%81%8e%e3%81%8e%e3%81%a6')}|大崎ドロップ（シュノーケルでも）|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA170039-840x630.jpg
2026-10-17|マンタ|ISG_W|manta|{PN}|{pn('%e6%82%a0%e3%80%85%e3%81%a8%e9%80%9a%e3%82%8a%e9%81%8e%e3%81%8e%e3%81%a6')}|川平石崎マンタスクランブル|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA170047-840x630.jpg
2026-10-16|ネッタイミノカサゴ|ISG_W|osaki|{PN}|{pn('%e3%81%8f%e3%81%a4%e3%82%8d%e3%81%90%e3%82%a6%e3%82%b5%e3%82%ae')}|大崎ハナゴイリーフ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA160004-840x630.jpg
2026-10-16|ゴシキエビ、アオウミガメ、ユビエダハマサンゴ|ISG_W|osaki|{PN}|{pn('%e3%81%8f%e3%81%a4%e3%82%8d%e3%81%90%e3%82%a6%e3%82%b5%e3%82%ae')}|大崎カメハウス|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA160022-840x630.jpg
2026-10-16|ワモンダコ|ISG_W|osaki|{PN}|{pn('%e3%81%8f%e3%81%a4%e3%82%8d%e3%81%90%e3%82%a6%e3%82%b5%e3%82%ae')}|大崎ドロップ|https://www.painushima-divesite.com/system/wp-content/uploads/2026/10/PA160044-840x630.jpg
2026-11-29|カクレクマノミ|ISG_E||{PN}|{pn('%e6%9c%ac%e6%97%a5%e3%82%82%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%82%81%e3%81%ae%e7%9f%b3%e5%9e%a3%e5%b3%b6%ef%bd%9e')}|桜口アウトリーフ南（東海岸）|{PNIMG}DJI_20261129085159_0003_D-840x630.jpg
2026-11-29|グルクン、ホワイトチップシャーク、ウミガメ|ISG_E|miyarabay|{PN}|{pn('%e6%9c%ac%e6%97%a5%e3%82%82%e5%8c%97%e9%a2%a8%e5%bc%b7%e3%82%81%e3%81%ae%e7%9f%b3%e5%9e%a3%e5%b3%b6%ef%bd%9e')}|宮良湾ドロップ|{PNIMG}DJI_20261129085159_0003_D-840x630.jpg
2026-11-27|ウミガメ、タイマイ、クマササハナムロ|KUR||{PN}|{pn('%e7%9c%9f%e4%b8%8a%e3%82%92%e9%80%9a%e9%81%8e%e3%81%97%e3%81%a6%e3%82%a2%e3%83%a1%e3%82%a4%e3%82%b8%e3%83%b3%e3%82%b0%ef%bd%9e%ef%bc%81')}|黒島カメパラ（アオウミガメ3匹が同じ根に）|{PNIMG}DJI_20261127091548_0002_D-840x630.jpg
2026-11-27|マダラトビエイ、マンタ|PNR||{PN}|{pn('%e7%9c%9f%e4%b8%8a%e3%82%92%e9%80%9a%e9%81%8e%e3%81%97%e3%81%a6%e3%82%a2%e3%83%a1%e3%82%a4%e3%82%b8%e3%83%b3%e3%82%b0%ef%bd%9e%ef%bc%81')}|パナリビッグコーナー。マンタはシュノーケルでも水面から見えた|{PNIMG}DJI_20261127091548_0002_D-840x630.jpg
2026-11-24|トガリエビス、イシガキカエルウオ|ISG_E||{PN}|{pn('%e6%b5%9c%e5%b4%8e%e3%81%ae%e5%a5%a5%e3%81%95%e3%82%93%e3%81%93%e3%81%a8')}|釜口アウトリーフ（東海岸）|{PNIMG}DJI_20261124131035_0002_D-840x630.jpg
2026-11-24|アカヒメジ、アカハチハゼ、アジアコショウダイ、カクレクマノミ、コクテンフグ、ウミガメ|ISG_E||{PN}|{pn('%e6%b5%9c%e5%b4%8e%e3%81%ae%e5%a5%a5%e3%81%95%e3%82%93%e3%81%93%e3%81%a8')}|桜口アウトリーフ南（東海岸）|{PNIMG}DJI_20261124131035_0002_D-840x630.jpg
2026-11-24|セジロクマノミ、ハマクマノミ|ISG_E||{PN}|{pn('%e6%b5%9c%e5%b4%8e%e3%81%ae%e5%a5%a5%e3%81%95%e3%82%93%e3%81%93%e3%81%a8')}|桜口アウトリーフ（東海岸）|{PNIMG}DJI_20261124131035_0002_D-840x630.jpg
2026-11-23|アサドスズメダイ、シコクスズメダイ、クマノミ、ウミガメ|ISG_W|osaki|{PN}|{pn('3%e9%80%a3%e4%bc%91%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%af')}|大崎ハナゴイリーフ。クマノミの赤ちゃん13匹|{PNIMG}DJI_20261123090910_0001_D-840x630.jpg
2026-11-23|マンタ|ISG_W|manta|{PN}|{pn('3%e9%80%a3%e4%bc%91%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%af')}|川平石崎マンタシティ。メインの根に1枚|{PNIMG}DJI_20261123090910_0001_D-840x630.jpg
2026-11-23|デバスズメダイ、ハナミノカサゴ|TAK||{PN}|{pn('3%e9%80%a3%e4%bc%91%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%af')}|竹富島ジャガリコ（竹富島の北）|{PNIMG}DJI_20261123090910_0001_D-840x630.jpg
2026-11-22|ウミガメ、モンツキカエルウオ|KUR||{PN}|{pn('%e3%83%91%e3%83%8a%e3%83%aa%e3%83%9e%e3%83%b3%e3%82%bf%e3%82%82%e3%82%b7%e3%83%bc%e3%82%ba%e3%83%b3%e3%82%a4%e3%83%b3%ef%bc%81')}|黒島カメパラ|{PNIMG}DJI_20261122091121_0002_D-840x630.jpg
2026-11-22|セジロクマノミ、ヒトヅラハリセンボン、マンタ|KUR||{PN}|{pn('%e3%83%91%e3%83%8a%e3%83%aa%e3%83%9e%e3%83%b3%e3%82%bf%e3%82%82%e3%82%b7%e3%83%bc%e3%82%ba%e3%83%b3%e3%82%a4%e3%83%b3%ef%bc%81')}|黒島マンタランチ|{PNIMG}DJI_20261122091121_0002_D-840x630.jpg
2026-11-22|マンタ|PNR||{PN}|{pn('%e3%83%91%e3%83%8a%e3%83%aa%e3%83%9e%e3%83%b3%e3%82%bf%e3%82%82%e3%82%b7%e3%83%bc%e3%82%ba%e3%83%b3%e3%82%a4%e3%83%b3%ef%bc%81')}|新城島ビッグコーナー。クリーニング中|{PNIMG}DJI_20261122091121_0002_D-840x630.jpg
2026-11-21|ウミガメ、タイマイ、ナンヨウハギ、ホワイトチップシャーク|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e4%b8%8b%e3%81%ab%e3%83%89%e8%bf%ab%e5%8a%9b%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島タートルリーフ。ナンヨウハギは幼魚|{PNIMG}PB210107-840x630.jpg
2026-11-21|モンツキカエルウオ|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e4%b8%8b%e3%81%ab%e3%83%89%e8%bf%ab%e5%8a%9b%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島V字ドロップ|{PNIMG}PB210107-840x630.jpg
2026-11-21|ネッタイミノカサゴ|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e4%b8%8b%e3%81%ab%e3%83%89%e8%bf%ab%e5%8a%9b%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島仲本ケーブ（洞窟）|{PNIMG}PB210107-840x630.jpg
2026-11-21|マンタ|KUR||{PN}|{pn('%e6%b0%b4%e9%9d%a2%e4%b8%8b%e3%81%ab%e3%83%89%e8%bf%ab%e5%8a%9b%e3%83%9e%e3%83%b3%e3%82%bf')}|黒島。ランチ休憩中に水面でプランクトンを食べていた|{PNIMG}PB210107-840x630.jpg
2026-11-20|クマノミ、ハマクマノミ|ISG_E||{PN}|{pn('%e6%b0%b4%e6%b8%a9%e3%82%88%e3%82%8a%e6%b0%97%e6%b8%a9%e3%81%ae%e6%96%b9%e3%81%8c%e4%bd%8e%e3%81%84')}|桜口アウトリーフ（東海岸）|{PNIMG}DJI_20261120083458_0001_D-840x630.jpg
2026-11-20|ハマクマノミ|ISG_E|miyarabay|{PN}|{pn('%e6%b0%b4%e6%b8%a9%e3%82%88%e3%82%8a%e6%b0%97%e6%b8%a9%e3%81%ae%e6%96%b9%e3%81%8c%e4%bd%8e%e3%81%84')}|宮良湾ハマクマノミ城（十数匹）|{PNIMG}DJI_20261120083458_0001_D-840x630.jpg
2026-11-20|ウミガメ、カスミチョウチョウウオ、グルクン、ハナゴイ、コブシメ|ISG_E|miyarabay|{PN}|{pn('%e6%b0%b4%e6%b8%a9%e3%82%88%e3%82%8a%e6%b0%97%e6%b8%a9%e3%81%ae%e6%96%b9%e3%81%8c%e4%bd%8e%e3%81%84')}|宮良湾トカキンの根|{PNIMG}DJI_20261120083458_0001_D-840x630.jpg
2026-11-23|ユビエダハマサンゴ|ISG_W|osaki|{PN}|{pn('3%e9%80%a3%e4%bc%91%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%af')}|大崎ハナゴイリーフ。アサドスズメダイ・シコクスズメダイが群れるサンゴ|
2026-11-23|コモンシコロサンゴ|TAK||{PN}|{pn('3%e9%80%a3%e4%bc%91%e6%9c%80%e7%b5%82%e6%97%a5%e3%81%af')}|竹富島ジャガリコ（ジャガイモが集まったような大きな群体）|
2026-11-20|アオサンゴ|ISG_E|miyarabay|{PN}|{pn('%e6%b0%b4%e6%b8%a9%e3%82%88%e3%82%8a%e6%b0%97%e6%b8%a9%e3%81%ae%e6%96%b9%e3%81%8c%e4%bd%8e%e3%81%84')}|宮良湾ハマクマノミ城（ハマクマノミが十数匹集まるアオサンゴ）|
2026-11-28|アカククリ|ISG_W|osaki|{AQ}|{aq('北風に負けずに楽しんできました')}|大崎方面で魚の群れ|2026.11.28.03.jpg
2026-11-28|ネムリブカ、デバスズメダイ、アナジャコの仲間|ISG_W|nagurabay|{AQ}|{aq('北風に負けずに楽しんできました')}|名蔵湾へ移動して|2026.11.28.03.jpg
2026-11-27|イソマグロ、ホワイトチップシャーク、スカシテンジクダイ、ニシキブダイ、シンジュタマガシラ、フタスジタマガシラ|ISG_W||{AQ}|{aq('天気予報がいい方向にハズレてグッドx2')}|ポイント名の記載なし（大物狙いのポイント。ニシキブダイは幼魚）|2026.11.27.02.jpg
2026-11-26|アカククリ、キンメモドキ、ノコギリダイ、ハナゴンベ、オドリハゼ|ISG_W||{AQ}|{aq('降水量多いけど透明度good')}|ポイント名の記載なし。キンメモドキの群れが育っている|2026.11.26.02.jpg
2026-11-16|ウミガメ、クマノミ|ISG_W||{AQ}|{aq('母娘で海遊び')}|シュノーケル・スキンダイビングと体験ダイビング（浅場）|2026.11.16.01.jpg
2026-11-13|ノコギリダイ、カクレクマノミ、アカククリ、キンメモドキ、ウミガメ|ISG_W||{AQ}|{aq('穏やかな体験ダイビング')}|体験ダイビング（浅場）|2026.11.13.04.jpg
2026-11-02|ヤシャハゼ、ヒレナガネジリンボウ、ハダカハオコゼ、ウミガメ、ハナゴンベ、デバスズメダイ|ISG_W||{AQ}|{aq('穏やかな海とポカポカ陽気')}|カメ4匹。ハナゴンベは少し深場|2026.11.02.02.jpg
2026-11-01|マンタ|ISG_W|manta|{AQ}|{aq('束の間の休息')}|メスのマンタ3枚|2026.11.01.03.jpg
2026-11-01|ハナゴンベ、ハダカハオコゼ|ISG_W|osaki|{AQ}|{aq('束の間の休息')}|大崎方面。ハナゴンベは若魚|2026.11.01.03.jpg
2026-10-31|ナカモトイロワケハゼ、ヤマブキハゼ、オドリハゼ、イチモンジコバンハゼ|ISG_W||{AQ}|{aq('ハゼリクエストで')}|イチモンジコバンハゼの幼魚は浅いところ|2026.10.31.01.jpg
2026-10-30|アケボノハゼ、バラクーダ、ウミガメ|ISG_W||{AQ}|{aq('とってもお得な1ダイブ')}|アケボノハゼは深場。バラクーダの群れは浅場で|2026.10.30.03.jpg
2026-10-29|ヒレナガネジリンボウ、ヤシャハゼ、ハマクマノミ|ISG_W||{AQ}|{aq('秋晴れの中のダイビング')}|大崎・名蔵湾方面。ハマクマノミは赤ちゃん|2026.10.29.03.jpg
2026-10-18|ミヤコキンセンスズメダイ、ウミウシカクレエビ、ニセアカホシカクレエビ、カサイダルマハゼ|ISG_W|yonehara|{AQ}|{aq('最終日もにぎやかに♪')}|米原|2026.10.18.03.jpg
2026-10-17|ウミガメ、ハナゴンベ|ISG_W||{AQ}|{aq('亀、カメ、かめ')}|カメ5匹以上|2026.10.17.03.jpg
2026-10-16|スミレナガハナダイ、イソマグロ|ISG_W|yarabuzaki|{AQ}|{aq('予想外の幸運')}|屋良部崎|2026.10.16.04.jpg
2026-10-16|マンタ|ISG_W|kabira|{AQ}|{aq('予想外の幸運')}|川平。マンタポイントではない地形ポイントで求愛中のマンタ|2026.10.16.04.jpg
2026-10-15|スミレナガハナダイ、マダラトビエイ、イソマグロ、デバスズメダイ|ISG_W||{AQ}|{aq('イソマグロ狙って')}|マダラトビエイは水深40mほど。デバスズメダイは浅場|2026.10.15.03.jpg
2026-10-14|アカククリ、ハダカハオコゼ、ツバメウオ、ウミガメ|ISG_W|osaki|{AQ}|{aq('カメを追うツバメウオ達')}|大崎方面|2026.10.14.04.jpg
2026-10-13|マンタ、ホソカマス|ISG_W|manta|{AQ}|{aq('マンタに恋い焦がれて')}|マンタのオスとメス|2026.10.13.03.jpg
2026-10-12|マンタ|ISG_W|kabira|{AQ}|{aq('ゲストさんに相乗り')}|川平。メス2枚|2026.10.12.03.jpg
2026-10-11|オドリハゼ、リングアイジョーフィッシュ|ISG_W||{AQ}|{aq('久々に川平に帰ってきたぁ')}|崎枝から出航し大崎・名蔵湾方面|2026.10.11.04.jpg
2026-10-11|マンタ|ISG_W|manta|{AQ}|{aq('久々に川平に帰ってきたぁ')}|メス3枚|2026.10.11.04.jpg
2026-10-10|アカククリ、ツバメウオ、デバスズメダイ、アナジャコの仲間|ISG_W||{AQ}|{aq('記念ダイブ-7')}|大崎・名蔵湾方面。デバスズメダイの子供は浅場|2026.10.10.01.jpg
2026-10-09|ウミガメ、アカエソ、ニセアカホシカクレエビ、ネオンテンジクダイ、デバスズメダイ|ISG_W|osaki|{AQ}|{aq('涼しげな天候に')}|大崎方面|2026.10.09.04.jpg
2026-10-05|アカククリ、ノコギリダイ、カクレクマノミ|ISG_W||{AQ}|{aq('家族で仲良くダイビング')}|崎枝から出航|2026.10.05.05.jpg
2026-10-04|マンタ|ISG_W||{AQ}|{aq('ゆったりマンタ鑑賞-2')}|川平・崎枝|2026.10.04.02.jpg
2026-10-04|カノコイセエビ|ISG_W||{AQ}|{aq('ゆったりマンタ鑑賞-2')}|地形ポイント|2026.10.04.02.jpg
2026-10-02|テンジクダイの仲間、ヨスジフエダイ、アカヒメジ、ウミガメ、マンタ|ISG_W|kabira|{AQ}|{aq('気持ち良いダイビング日和')}|川平から出航|2026.10.02.03.jpg
2026-09-27|アカククリ、ツバメウオ、キンメモドキ、デバスズメダイ、ノコギリダイ|ISG_W||{AQ}|{aq('浅場でのんびりと')}|崎枝から出航（大崎方面）|2026.09.27.05.jpg
2026-09-23|ネムリブカ、ハマクマノミ|ISG_W|yonehara|{AQ}|{aq('パパと一緒に')}|米原のシュノーケル。干潮近くでハマクマノミも近くに|2026.09.23.02.jpg
2026-09-22|ヒメアイゴ、スマ、テングハギ|ISG_W||{AQ}|{aq('のどかな海とちょっとハードな海')}|大崎・名蔵湾方面|2026.09.22.03.jpg
2026-09-22|マンタ|ISG_W|manta|{AQ}|{aq('のどかな海とちょっとハードな海')}|6枚|2026.09.22.03.jpg
2026-09-21|ウミガメ|ISG_W||{AQ}|{aq('カメさんとの戯れ')}|体験ダイビングも|2026.09.21.02.jpg
2026-09-20|ヒレナガネジリンボウ、コトブキテッポウエビ、アカメハゼ、ハナゴンベ、ウミガメ|ISG_W||{AQ}|{aq('ハゼとエビの共生')}||2026.09.20.05.jpg
2026-09-19|ヒレナガネジリンボウ、ヤシャハゼ、アカククリ、コブシメ|ISG_W||{AQ}|{aq('久々にセットで出会えた')}|コブシメは成長途中|2026.09.19.03.jpg
2026-09-14|ヒメアイゴ、ハマクマノミ|ISG_W||{AQ}|{aq('捕食シーンの生態観察')}|ハマクマノミは幼魚|2026.09.14.05.jpg
2026-09-13|ヒレナガネジリンボウ、ハナヒゲウツボ、ハダカハオコゼ、ウミガメ|ISG_W|osaki|{AQ}|{aq('秋晴れの一日')}|大崎エリア。ハナヒゲウツボは幼魚、ハダカハオコゼは白い個体|2026.09.13.04.jpg
2026-09-12|ウミガメ、ホンソメワケベラ|ISG_W|osaki|{AQ}|{aq('ホンソメワケベらのお掃除')}|大崎|2026.09.12.04.jpg
2026-09-12|ツバメウオ、アナジャコの仲間|ISG_W|nagurabay|{AQ}|{aq('ホンソメワケベらのお掃除')}|湾内|2026.09.12.04.jpg
2026-09-06|ヒメアイゴ、ヒレナガハギ、ネオンテンジクダイ|ISG_W|nagurabay|{AQ}|{aq('最終日も満喫-4')}|名蔵湾内のサンゴが増えてきたポイント。ヒレナガハギは幼魚|2026.09.06.02.jpg
2026-09-05|ツバメウオ、デバスズメダイ、クロオビアトヒキテンジクダイ、ネオンテンジクダイ、イトヒキテンジクダイ|ISG_W|nagurabay|{AQ}|{aq('名蔵湾内でお楽しみ')}|名蔵湾内|2026.09.05.04.jpg
2026-08-31|ヤマブキハゼ、オキナワベニハゼ、カサイダルマハゼ|ISG_W||{AQ}|{aq('ハゼ探し')}||2026.08.31.03.jpg
2026-08-30|カツオ|ISG_W|kabira|{AQ}|{aq('お祝いの日')}|川平の海。キビナゴを追う群れ|2026.08.30.02.jpg
2026-08-28|ハナゴンベ、ハナゴイ、ゴシキエビ、シロオビハゼ|ISG_W|kabira|{AQ}|{aq('ハナゴンベ')}|川平の海|2026.08.28.02.jpg
2026-08-27|ユメウメイロ、スカシテンジクダイ、カスミアジ|ISG_W|yonehara|{AQ}|{aq('ゲストさんの予定通り！？（笑）')}|米原。カスミアジが小魚を狙う|2026.08.27.05.jpg
2026-08-10|ウミガメ|ISG_W||{AQ}|{aq('台風明けて')}|荒川エリア|2026.08.10.04.jpg
2026-08-10|キンメモドキ|ISG_W|yonehara|{AQ}|{aq('台風明けて')}|米原エリア|2026.08.10.04.jpg
2026-08-10|カノコイセエビ|ISG_W|yoshihara|{AQ}|{aq('台風明けて')}|吉原の地形ポイント|2026.08.10.04.jpg
2026-07-29|アカシマシラヒゲエビ、アナジャコの仲間|ISG_W|kabira|{AQ}|{aq('穏やか～な海-2')}|川平の海。その後は浅場で|2026.07.29.02.jpg
2026-07-28|ダンスゴビーシュリンプ、オドリハゼ、ハナゴンベ、ハナゴイ|ISG_W||{AQ}|{aq('マンタも夏休み！？')}|地形ポイントなど|2026.07.28.03.jpg
2026-07-27|ウミガメ、カクレクマノミ|ISG_W|yonehara|{AQ}|{aq('賑やかな海')}|アオウミガメ。シュノーケルも|2026.07.27.06.jpg
2026-07-18|アカシマシラヒゲエビ、スザクサラサエビ、テングカワハギ|ISG_W||{AQ}|{aq('好みの合うお二人')}|川平の海。テングカワハギは幼魚|2026.07.18.03.jpg
2026-07-17|ウミガメ、イシガキカエルウオ、クロイトハゼ、エソの仲間|ISG_W|kabira|{AQ}|{aq('自然界の営み')}|川平の海。カエルウオがカメの甲羅の藻を食べる|esokuroitohaze.jpg
|マンタ|ISG_W|manta|{MD}|{MDU}|川平石崎マンタスクランブル（根の上7〜13m）・マンタシティ。9〜10月は繁殖シーズン|
|ミナミハタンポ、アカマツカサ、カノコイセエビ|ISG_W|yoshihara|{MD}|{MDU}|吉原アーチ（シードー）の洞窟|
|ウミガメ、メガネモチノウオ|ISG_W|yoshihara|{MD}|{MDU}|山原（やんばれ）。水深約5mの浅いリーフと砂地|
|デバスズメダイ、アカネハナゴイ、スミレナガハナダイ|ISG_W|yonehara|{MD}|{MDU}|米原Wリーフ（フカピー）|
|アカネハナゴイ、キンギョハナダイ|ISG_W|yonehara|{MD}|{MDU}|樹下美人（リーフ上8m）|
|カエルアンコウ、ハダカハオコゼ、モンツキカエルウオ、ハナヒゲウツボ|ISG_W|yonehara|{MD}|{MDU}|米原キャンプ場前（米原ビーチ前）の白砂に点在する根|
|チョウチョウウオ、ロクセンスズメダイ、スカシテンジクダイ、キンメモドキ|ISG_W||{MD}|{MDU}|荒川ロックレイク（白砂の根）|
|スカシテンジクダイ、ウスモモテンジクダイ、タカサゴ、カスミアジ、カツオ|ISG_W||{MD}|{MDU}|荒川Wアーチ|
|スカシテンジクダイ、キンメモドキ、ケラマハナダイ、ヨスジフエダイ、アカシマシラヒゲエビ、アザハタ|ISG_W||{MD}|{MDU}|シュリンプガーデン（川平エリア、水深22mの根）|
|カスミチョウチョウウオ、ウミガメ、マダラトビエイ|ISG_W|sukuji|{MD}|{MDU}|底地アウト（外洋のドロップオフ）|
|タカサゴ、スミレナガハナダイ、メガネモチノウオ、カクレクマノミ|ISG_W|sukuji|{MD}|{MDU}|底地グルクンの根|
|マンタ、イソマグロ、トンガリサカタザメ、ウミガメ|KOH|yonara|{MD}|{MDU}|ヨナラ水道（クリーニングステーションは26m前後）|
|マンタ|PNR||{MD}|{MDU}|パナリビッグコーナー（根の上5mほど）|
|キンギョハナダイ、スカシテンジクダイ|PNR||{MD}|{MDU}|パナリ竜宮の根（最大10m）|
|スカシテンジクダイ、ハナヒゲウツボ|KUR||{MD}|{MDU}|黒島テラピー（最大8mほどの白砂）|
|キンメモドキ、スカシテンジクダイ|KUR||{MD}|{MDU}|黒島キンメの根|
|カスミチョウチョウウオ、タカサゴ、イソマグロ、ツムブリ、ハナゴンベ、ネムリブカ|KUR||{MD}|{MDU}|黒島V字ポイント・仲本ケーブ|
|イソマグロ、バラクーダ、ツムブリ、ロウニンアジ、マンタ、ハンマーヘッドシャーク|ISG||{MD}|{MDU}|トカキンの根（石西礁湖の外洋側。位置の記載なし）|
|ヨスジフエダイ、デバスズメダイ、アオバスズメダイ、スカシテンジクダイ、ハナヒゲウツボ|TAK||{MD}|{MDU}|竹富島南 ビタローの根|
|デバスズメダイ、スカシテンジクダイ、ヨスジフエダイ、ヤシャハゼ、ヒレナガネジリンボウ、ギンガハゼ、チンアナゴ|TAK||{MD}|{MDU}|竹富島南 ミドルブック（じゃがいもの根）|
|タテジマキンチャクダイ、ヤシャハゼ、ギンガハゼ、ヒレナガネジリンボウ|TAK||{MD}|{MDU}|竹富島南 リトルクリーチャーズホーム（幼魚が多い）|
|デバスズメダイ、スカシテンジクダイ|TAK||{MD}|{MDU}|ミルキーウェイ（白砂）|
|スカシテンジクダイ、ヨスジフエダイ、アカククリ|TAK||{MD}|{MDU}|竹富島ジャガリコの根（竹富島の北、浅い）|
|チンアナゴ、カエルアンコウモドキ、フリソデエビ、マダラトビエイ、マンタ、テングカワハギ|KOH||{MD}|{MDU}|三つ石（嘉弥真島へ向かう途中）|
|ネムリブカ、アカマツカサ、コブシメ|ISG_C||{MD}|{MDU}|午の方石（水深7〜8mのリーフ。冬〜春はコブシメの産卵）|
|バラクーダ、マダラトビエイ、ネムリブカ|ISG_E||{MD}|{MDU}|宮良アウトリーフ（港から東へ5分の外洋）|
|クマノミ、カクレクマノミ、ハマクマノミ|ISG_W|sakieda|{MD}|{MDU}|崎枝迷路。浅瀬のサンゴでクマノミ5種すべて|
|グルクマ、マンタ|ISG_W|ogamizaki|{MD}|{MDU}|御神崎コーラルウェーブ|
|ウミガメ|ISG_W|ogamizaki|{MD}|{MDU}|御神崎タートルキス（水深8m前後の棚にアオウミガメ）|
|カスミチョウチョウウオ、アカネハナゴイ、キンギョハナダイ、マダラトビエイ|ISG_W|ogamizaki|{MD}|{MDU}|御神崎カスミの根|
|バラクーダ、イソマグロ|ISG_W|yarabuzaki|{MD}|{MDU}|屋良部崎コーナー|
|ハナゴイ、キンギョハナダイ、コブシメ、ナカモトイロワケハゼ、ハマクマノミ|ISG_W|osaki|{MD}|{MDU}|大崎ハナゴイリーフ（5mからのスロープ。コブシメの産卵は冬〜春）|
|スカシテンジクダイ、キンメモドキ、ハナミノカサゴ、ヒレナガネジリンボウ、ニチリンダテハゼ、チンアナゴ、タカサゴ|ISG_W|osaki|{MD}|{MDU}|大崎ミノカサゴ宮殿|
|ネオンテンジクダイ|ISG_W|nagurabay|{MD}|{MDU}|マッシュII（名蔵湾、浅瀬のサンゴ）|
|ハマクマノミ、コブシメ|ISG_W|nagurabay|{MD}|{MDU}|ハーガッター（干潮でサンゴが水面に出る浅瀬。冬はコブシメの産卵）|
|アカククリ、チンアナゴ、ヤシャハゼ|ISG_W|nagurabay|{MD}|{MDU}|アカククリパラダイス（名蔵湾の西側）|
|モエギハゼ|ISG_W|nagurabay|{MD}|{MDU}|モエギ牧場（モエギハゼは30m以深）|
|ハマクマノミ|ISG_W|nagurabay|{MD}|{MDU}|シコロの根（コモンシコロサンゴの大群落）|
|コモンシコロサンゴ|ISG_W|nagurabay|{MD}|{MDU}|シコロの根（コモンシコロサンゴの大群落）|
|ニシキテグリ、モンハナシャコ、コブシメ、アカククリ、ハナヒゲウツボ、キンメモドキ|ISG_N|itona|{MD}|{MDU}|伊土名水路|
|バラクーダ、ギンガメアジ、ロウニンアジ、イソマグロ、カスミチョウチョウウオ|ISG_N|ibaruma|{MD}|{MDU}|伊原間沖の根（11〜5月はイソマグロ）|
|スカシテンジクダイ、キンメモドキ、ユカタハタ、ミナミホタテウミヘビ|ISG_N||{MD}|{MDU}|ビッグマウンテン（北部）|
|キンギョハナダイ、アカネハナゴイ、スミレナガハナダイ、メガネモチノウオ、イソマグロ|ISG_N|ibaruma|{MD}|{MDU}|ハナダイの根（伊原間湾の北のリーフ）|
|チョウチョウウオ|ISG_N|hirano|{MD}|{MDU}|平野インリーフ（島最北端のリーフ、最大13m）|
|カスミチョウチョウウオ、イソマグロ|ISG_N|hirakubozaki|{MD}|{MDU}|平久保灯台下|
|イソマグロ、ロウニンアジ|ISG_E||{MD}|{MDU}|安良口（島の東側）|
"""
# iNaturalist の観察記録（harvest.py の inat 候補から）: 観察日|和名|学名|緯度|経度|誤差m(空=記載なし)|位置ぼかし(1)|グレード|CC写真|URL
INAT_SRC = "iNaturalist"
INAT = """
2026-12-14|ヤシャハゼ|Stonogobiops yasha|24.4204527867|124.0787509217||0|research||https://www.inaturalist.org/observations/422078677
2026-12-14|ヤシャハゼ|Stonogobiops yasha|24.4204527867|124.0787509217||0|research||https://www.inaturalist.org/observations/422078676
2026-12-14|ヤシャハゼ|Stonogobiops yasha|24.4204527867|124.0787509217||0|research||https://www.inaturalist.org/observations/422076022
2026-12-14|ヤシャハゼ|Stonogobiops yasha|24.4204527867|124.0787509217||0|research||https://www.inaturalist.org/observations/422076018
2026-12-14|スミゾメハナハゼ|Ptereleotris rubristigma|24.4204527867|124.0787509217||0|needs_id||https://www.inaturalist.org/observations/422076015
2026-12-14|ヒレナガネジリンボウ|Stonogobiops nematodes|24.4204527867|124.0787509217||0|research||https://www.inaturalist.org/observations/422076014
2026-12-14|ヒレナガネジリンボウ|Stonogobiops nematodes|24.4204527867|124.0787509217||0|research||https://www.inaturalist.org/observations/422076013
2026-12-13|イシガキカエルウオ|Ecsenius yaeyamaensis|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421882697
2026-12-13|タレクチベラ|Hemigymnus melapterus|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421882696
2026-12-13|ヒレナガハギ|Zebrasoma velifer|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421882693
2026-12-13|キンギョハナダイ|Pseudanthias nobilis|24.4228818467|124.07518606||0|needs_id||https://www.inaturalist.org/observations/421882692
2026-12-13|アカネハナゴイ|Nemanthias dispar|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421882691
2026-12-13|ユカタハタ|Cephalopholis miniata|24.4228818467|124.07518606||0|needs_id||https://www.inaturalist.org/observations/421882687
2026-12-13|クロユリハゼ|Ptereleotris evides|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421882683
2026-12-13|ハナダイダマシ|Lepidozygus tapeinosoma|24.4228818467|124.07518606||0|needs_id||https://www.inaturalist.org/observations/421882681
2026-12-13|ハナダイダマシ|Lepidozygus tapeinosoma|24.4228818467|124.07518606||0|needs_id||https://www.inaturalist.org/observations/421882678
2026-12-13|ハナダイダマシ|Lepidozygus tapeinosoma|24.4228818467|124.07518606||0|needs_id||https://www.inaturalist.org/observations/421882677
2026-12-13|ハナダイダマシ|Lepidozygus tapeinosoma|24.4228818467|124.07518606||0|needs_id||https://www.inaturalist.org/observations/421882671
2026-12-13|クロユリハゼ|Ptereleotris evides|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421882669
2026-12-13|フタイロカエルウオ|Ecsenius bicolor|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421882662
2026-12-13|ハタタテハゼ|Nemateleotris magnifica|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421882660
2026-12-13|オキフエダイ|Lutjanus fulvus|24.4228818467|124.07518606||0|needs_id||https://www.inaturalist.org/observations/421882659
2026-12-13|タテスジハタ|Gracila albomarginata|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421877490
2026-12-13|マルスズメダイ|Pycnochromis ovatiformis|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421877447
2026-12-13|タイワンスズメダイ|Azurina elerae|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421877411
2026-12-13|タテスジハタ|Gracila albomarginata|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421877406
2026-12-13|ヤマブキスズメダイ|Amblyglyphidodon aureus|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421877404
2026-12-13|ハナゴンベ|Serranocirrhitus latus|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421877399
2026-12-13|スミレヤッコ|Centropyge venusta|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421877395
2026-12-13|オキフエダイ|Lutjanus fulvus|24.4228818467|124.07518606||0|needs_id||https://www.inaturalist.org/observations/421877388
2026-12-13|ソメワケイソハゼ|Eviotops nigriventris|24.4228818467|124.07518606||0|needs_id||https://www.inaturalist.org/observations/421877382
2026-12-13|オグロクロユリハゼ|Ptereleotris heteroptera|24.4228818467|124.07518606||0|research||https://www.inaturalist.org/observations/421877376
2026-12-13|シコクスズメダイ|Pycnochromis margaritifer|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877369
2026-12-13|シコクスズメダイ|Pycnochromis margaritifer|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877368
2026-12-13|モンツキハギ|Acanthurus olivaceus|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877367
2026-12-13|クロユリハゼ|Ptereleotris evides|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877366
2026-12-13|ツバメタナバタウオ|Assessor randalli|24.4490491267|124.0722768867||0|needs_id||https://www.inaturalist.org/observations/421877361
2026-12-13|ヒメアオギハゼ|Trimma flavatrum|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877359
2026-12-13|ヒメアオギハゼ|Trimma flavatrum|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877357
2026-12-13|アオギハゼ|Trimma caudomaculatum|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877356
2026-12-13|ナミダクロハギ|Acanthurus japonicus|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877349
2026-12-13|アオギハゼ|Trimma caudomaculatum|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877347
2026-12-13|ヒトスジモチノウオ|Oxycheilinus unifasciatus|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877322
2026-12-13|ヒメアオギハゼ|Trimma flavatrum|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877321
2026-12-13|セナキルリスズメダイ|Chrysiptera starcki|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877320
2026-12-13|オビテンスモドキ|Novaculichthys taeniourus|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877313
2026-12-13|ギチベラ|Epibulus insidiator|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877312
2026-12-13|イシガキカエルウオ|Ecsenius yaeyamaensis|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877310
2026-12-13|セナキルリスズメダイ|Chrysiptera starcki|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877306
2026-12-13|ハタタテハゼ|Nemateleotris magnifica|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877302
2026-12-13|ヒメニセモチノウオ|Pseudocheilinus evanidus|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877301
2026-12-13|サラサゴンベ|Cirrhitichthys falco|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877297
2026-12-13|オグロクロユリハゼ|Ptereleotris heteroptera|24.4490491267|124.0722768867||0|research||https://www.inaturalist.org/observations/421877295
2026-12-13|デバスズメダイ|Chromis viridis|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877294
2026-12-13|フィリピンスズメダイ|Pomacentrus philippinus|24.4165756867|124.09085396||0|needs_id||https://www.inaturalist.org/observations/421877290
2026-12-13|キツネアマダイ|Malacanthus latovittatus|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877288
2026-12-13|ツマジロモンガラ|Sufflamen chrysopterum|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877287
2026-12-13|ミヤケベラ|Labropsis xanthonota|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877285
2026-12-13|チンアナゴ|Heteroconger hassi|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877284
2026-12-13|ヒメダテハゼ|Amblyeleotris steinitzi|24.4165756867|124.09085396||0|needs_id||https://www.inaturalist.org/observations/421877283
2026-12-13|マナベベラ|Labropsis manabei|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877279
2026-12-13|ハナビラクマノミ|Amphiprion perideraion|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877278
2026-12-13|ミナミハタタテダイ|Heniochus chrysostomus|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877277
2026-12-13|ゴマハギ|Zebrasoma scopas|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877229
2026-12-13|オビブダイ|Scarus schlegeli|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877228
2026-12-13|ヘラルドコガネヤッコ|Centropyge heraldi|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877227
2026-12-13|ハナグロチョウチョウウオ|Chaetodon ornatissimus|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877153
2026-12-13|ムナテンベラ|Halichoeres melanochir|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877149
2026-12-13|アオギハゼ|Trimma caudomaculatum|24.4165756867|124.09085396||0|needs_id||https://www.inaturalist.org/observations/421877148
2026-12-13|ニジハタ|Cephalopholis urodeta|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877143
2026-12-13|エリグロギンポ|Crossosalarias macrospilus|24.4165756867|124.09085396||0|needs_id||https://www.inaturalist.org/observations/421877141
2026-12-13|ホホスジシノビハゼ|Ctenogobiops crocineus|24.4165756867|124.09085396||0|needs_id||https://www.inaturalist.org/observations/421877140
2026-12-13|ムナテンベラ|Halichoeres melanochir|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877127
2026-12-13|イシガキカエルウオ|Ecsenius yaeyamaensis|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877126
2026-12-13|ヒメアイゴ|Siganus virgatus|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877123
2026-12-13|キビレブダイ|Scarus hypselopterus|24.5351737859|124.0974060396||1|needs_id||https://www.inaturalist.org/observations/421877121
2026-12-13|リュウキュウヒメジ|Parupeneus pleurostigma|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877120
2026-12-13|フタスジタマガシラ|Scolopsis bilineata|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877084
2026-12-13|シマタレクチベラ|Hemigymnus fasciatus|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877083
2026-12-13|マルスズメダイ|Pycnochromis ovatiformis|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877068
2026-12-13|クロモンガラ|Melichthys vidua|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877066
2026-12-13|アオイソハゼ|Eviotops prasites|24.4165756867|124.09085396||0|needs_id||https://www.inaturalist.org/observations/421877065
2026-12-13|アカモンガラ|Odonus niger|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877051
2026-12-13|イトカケホオカギハゼ|Ancistrogobius yoshigoui|24.4165756867|124.09085396||0|needs_id||https://www.inaturalist.org/observations/421877049
2026-12-13|ニチリンダテハゼ|Amblyeleotris randalli|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877030
2026-12-13|ハナヒゲウツボ|Rhinomuraena quaesita|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877029
2026-12-12|ガラスハゼ|Bryaninops yongei|24.4165756867|124.09085396||0|needs_id||https://www.inaturalist.org/observations/421877028
2026-12-12|ヒレグロコショウダイ|Plectorhinchus lessonii|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877020
2026-12-12|ハマクマノミ|Amphiprion frenatus|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877019
2026-12-12|ニセフウライチョウチョウウオ|Chaetodon lineolatus|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877012
2026-12-12|アサドスズメダイ|Pomacentrus lepidogenys|24.4165756867|124.09085396||0|needs_id||https://www.inaturalist.org/observations/421877001
2026-12-12|フウライチョウチョウウオ|Chaetodon vagabundus|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421877000
2026-12-12|ハゲブダイ|Chlorurus spilurus|24.4165756867|124.09085396||0|research||https://www.inaturalist.org/observations/421876996
2023-07-28|イケカツオ|Scomberoides lysan|24.4701672411|124.1834478348|7375|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/777666602/medium.jpg|https://www.inaturalist.org/observations/421729710
2026-12-12|ハナミノカサゴ|Pterois volitans|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537749
2026-12-11|シリキルリスズメダイ|Chrysiptera parasema|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537746
2026-12-12|ユメウメイロ|Caesio cuning|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537744
2026-12-12|メガネゴンベ|Paracirrhites arcatus|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537743
2026-12-12|アサドスズメダイ|Pomacentrus lepidogenys|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537742
2026-12-12|ナガニザ|Acanthurus nigrofuscus|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537741
2026-12-12|ミゾレチョウチョウウオ|Chaetodon kleinii|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537739
2026-12-12|ヒレナガハギ|Zebrasoma velifer|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537736
2026-12-12|クギベラ|Gomphosus varius|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537735
2026-12-12|レモンスズメダイ|Chrysiptera rex|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537730
2026-12-12|クレナイニセスズメ|Pictichromis porphyrea|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537728
2026-12-12|ヒレグロコショウダイ|Plectorhinchus lessonii|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537727
2026-12-12|ヒレフリサンカクハゼ|Fusigobius signipinnis|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537721
2026-12-12|ハタタテハゼ|Nemateleotris magnifica|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537720
2026-12-12|チゴベニハゼ|Trimma naudei|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537715
2026-12-12|ヤシャハゼ|Stonogobiops yasha|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537714
2026-12-12|ヤシャハゼ|Stonogobiops yasha|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537713
2026-12-12|ハチマキダテハゼ|Amblyeleotris diagonalis|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537712
2026-12-12|ハナミノカサゴ|Pterois volitans|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537709
2026-12-12|クジャクベラ|Paracheilinus carpenteri|24.4212827|124.0972354383||0|research||https://www.inaturalist.org/observations/421537708
2026-12-12|ミツボシクロスズメダイ|Dascyllus trimaculatus|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537705
2026-12-12|ハゲブダイ|Chlorurus spilurus|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537703
2026-12-12|クマノミ|Amphiprion clarkii|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537702
2026-12-12|クロユリハゼ|Ptereleotris evides|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537701
2026-12-12|ヤマブキベラ|Thalassoma lutescens|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537700
2026-12-12|シチセンチョウチョウウオ|Chaetodon punctatofasciatus|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537698
2026-12-12|セナキルリスズメダイ|Chrysiptera starcki|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537697
2026-12-12|ヤイトヤッコ|Genicanthus melanospilos|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537696
2026-12-12|スミレナガハナダイ|Pseudanthias pleurotaenia|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537693
2026-12-12|ツマグロサンカクハゼ|Fusigobius melacron|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537692
2026-12-12|スミレナガハナダイ|Pseudanthias pleurotaenia|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537691
2026-12-12|ナガサキスズメダイ|Pomacentrus nagasakiensis|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537689
2026-12-12|アケボノハゼ|Nemateleotris decora|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537688
2026-12-12|コクテンサザナミハギ|Ctenochaetus binotatus|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537683
2026-12-12|ダンダラダテハゼ|Amblyeleotris periophthalmus|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537682
2026-12-12|カンムリベラ|Coris aygula|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537681
2026-12-12|ヘラルドコガネヤッコ|Centropyge heraldi|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537677
2026-12-12|シチセンチョウチョウウオ|Chaetodon punctatofasciatus|24.4192476933|124.0718882283||0|research||https://www.inaturalist.org/observations/421537676
2026-12-12|カクレクマノミ|Amphiprion ocellaris|24.417319963|124.0715259623|122|0|research||https://www.inaturalist.org/observations/421537675
2026-12-12|ヒフキアイゴ|Siganus unimaculatus|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537674
2026-12-12|ナガニザ|Acanthurus nigrofuscus|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537673
2026-12-12|ソラスズメダイ|Pomacentrus coelestis|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537670
2026-12-12|チャイロヤッコ|Centropyge fisheri|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537667
2026-12-12|シリキルリスズメダイ|Chrysiptera parasema|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537666
2026-12-12|チャイロヤッコ|Centropyge fisheri|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537664
2026-12-12|ユメウメイロ|Caesio cuning|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537661
2026-12-12|チャイロヤッコ|Centropyge fisheri|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537660
2026-12-12|コガシラベラ|Thalassoma amblycephalum|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537655
2026-12-12|ゴマチョウチョウウオ|Chaetodon citrinellus|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537654
2026-12-12|バラフエダイ|Lutjanus bohar|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537651
2026-12-12|キンギョハナダイ|Pseudanthias nobilis|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537649
2026-12-12|カガミチョウチョウウオ|Chaetodon argentatus|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537646
2026-12-12|フタイロサンゴハゼ|Gobiodon quinquestrigatus|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537643
2026-12-12|コクテンサザナミハギ|Ctenochaetus binotatus|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537638
2026-12-12|アカハラヤッコ|Centropyge ferrugata|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537637
2026-12-12|スミツキトノサマダイ|Chaetodon plebeius|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537636
2026-12-12|ソメワケヤッコ|Centropyge bicolor|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537635
2026-12-12|エリグロギンポ|Crossosalarias macrospilus|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537634
2026-12-12|シンジュタマガシラ|Scolopsis margaritifera|24.4219656067|124.120179055||0|research||https://www.inaturalist.org/observations/421537630
2026-12-12|スミツキトノサマダイ|Chaetodon plebeius|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537627
2026-12-12|スジアラ|Plectropomus leopardus|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537625
2026-12-12|テングカワハギ|Oxymonacanthus longirostris|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537624
2026-12-12|ニシキテグリ|Synchiropus splendidus|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537621
2026-12-12|オヨギイソハゼ|Eviotops bifasciatus|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537620
2026-12-12|ナミハタ|Epinephelus ongus|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537619
2026-12-12|ウケグチイットウダイ|Neoniphon sammara|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537617
2026-12-12|オジロスズメダイ|Pomacentrus chrysurus|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537615
2026-12-12|ニジハタ|Cephalopholis urodeta|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537614
2026-12-12|ハゲブダイ|Chlorurus spilurus|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537611
2026-12-12|テングカワハギ|Oxymonacanthus longirostris|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537610
2026-12-11|リュウキュウヤライイシモチ|Cheilodipterus macrodon|24.4216685717|124.1262669983||0|needs_id||https://www.inaturalist.org/observations/421537609
2026-12-11|チリメンヤッコ|Chaetodontoplus mesoleucus|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537607
2026-12-11|シリキルリスズメダイ|Chrysiptera parasema|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537604
2026-12-11|ヒレナガスズメダイ|Neoglyphidodon nigroris|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537603
2026-12-11|シリキルリスズメダイ|Chrysiptera parasema|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537598
2026-12-11|アカククリ|Platax pinnatus|24.4216685717|124.1262669983||0|research||https://www.inaturalist.org/observations/421537596
2023-07-29|チンアナゴ|Heteroconger hassi|24.4685969891|124.1844005219|7218|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/777128494/medium.jpg|https://www.inaturalist.org/observations/421466391
2023-07-29|クロホシフエダイ|Lutjanus russellii|24.4254626996|124.0645885832|7218|1|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/777123984/medium.jpg|https://www.inaturalist.org/observations/421464432
2023-07-29|マジリアイゴ|Siganus puellus|24.4675342243|124.1853321173|6992|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/777122384/medium.jpg|https://www.inaturalist.org/observations/421463705
2023-07-29|ウメイロモドキ|Caesio teres|24.4771337126|124.1539799902|6890|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/777121684/medium.jpg|https://www.inaturalist.org/observations/421463339
2026-12-11|イッテンフエダイ|Lutjanus monostigma|24.3314783333|124.0791638333|3|0|needs_id||https://www.inaturalist.org/observations/421324627
2026-12-11|アケボノハゼ|Nemateleotris decora|24.43835589|124.0706203417||0|research||https://www.inaturalist.org/observations/421302329
2026-12-11|モンガラカワハギ|Balistoides conspicillum|24.4243080683|124.1006768417||0|research||https://www.inaturalist.org/observations/421302326
2026-12-11|ナミハタ|Epinephelus ongus|24.4243080683|124.1006768417||0|research||https://www.inaturalist.org/observations/421302324
2023-07-28|カンムリベラ|Coris aygula|24.4650033212|124.1727275483|6264|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/776174005/medium.jpg|https://www.inaturalist.org/observations/421007714
2023-07-28|カクレクマノミ|Amphiprion ocellaris|24.4696906937|124.1840571991|7375|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/776151626/medium.jpg|https://www.inaturalist.org/observations/420996323
2023-07-28|カスミアジ|Caranx melampygus|24.4696906937|124.1830272309|7166|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/776150559/medium.jpg|https://www.inaturalist.org/observations/420995746
2023-07-28|ヨスジフエダイ|Lutjanus kasmira|24.4672996834|124.1844917297|7149|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/776150320/medium.jpg|https://www.inaturalist.org/observations/420995531
2023-07-28|ヒレグロベラ|Bodianus loxozonus|24.4693782076|124.1816539399|7410|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/776149955/medium.jpg|https://www.inaturalist.org/observations/420995385
2026-12-07|アミチョウチョウウオ|Chaetodon rafflesii|24.5183774397|124.1527937207|16900|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/776045838/medium.jpg|https://www.inaturalist.org/observations/420947004
2026-12-04|ハイマツミドリイシ|Acropora millepora|24.3837843807|124.0311091135|6|1|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/776041686/medium.jpg|https://www.inaturalist.org/observations/420944725
2026-12-18|ミスジチョウチョウウオ|Chaetodon lunulatus|24.2259846094|124.160058945|7|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/776033864/medium.jpg|https://www.inaturalist.org/observations/420940820
2026-12-18|ヒメブダイ|Scarus oviceps|24.2107996443|124.0799005021|6|1|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/776033736/medium.jpg|https://www.inaturalist.org/observations/420940733
2026-12-18|ホシゴンベ|Paracirrhites forsteri|24.304128356|124.1944429568|7|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/776033596/medium.jpg|https://www.inaturalist.org/observations/420940666
2026-12-18|テングカワハギ|Oxymonacanthus longirostris|24.3242698019|124.1184279595|72|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/776033412/medium.jpg|https://www.inaturalist.org/observations/420940548
2026-12-18|マジリアイゴ|Siganus puellus|24.2337568727|124.1586767732|7|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/776033233/medium.jpg|https://www.inaturalist.org/observations/420940486
2026-12-18|ヒレナガハギ|Zebrasoma velifer|24.397314843|124.0069438031|7|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/776032853/medium.jpg|https://www.inaturalist.org/observations/420940255
2026-12-18|タレクチベラ|Hemigymnus melapterus|24.3792416917|124.1723577322|7|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/776029266/medium.jpg|https://www.inaturalist.org/observations/420938542
2026-11-14|オトメベラ|Thalassoma lunare|24.468925|124.1457221667|4|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/775934612/medium.jpg|https://www.inaturalist.org/observations/420887000
2026-11-14|アオヤガラ|Fistularia commersonii|24.4689883333|124.1456833333|4|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/775934580/medium.jpg|https://www.inaturalist.org/observations/420886986
2026-11-14|ルリスズメダイ|Chrysiptera cyanea|24.4692583333|124.1460028333|4|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/775934540/medium.jpg|https://www.inaturalist.org/observations/420886954
2026-11-14|タテシマフエフキ|Lethrinus obsoletus|24.4696416667|124.1466305|4|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/775934377/medium.jpg|https://www.inaturalist.org/observations/420886853
2026-11-14|フィリピンスズメダイ|Pomacentrus philippinus|24.4696416667|124.1466305|4|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/775934340/medium.jpg|https://www.inaturalist.org/observations/420886838
2026-11-14|サザナミハギ|Ctenochaetus striatus|24.4696416667|124.1466138333|4|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/775884804/medium.jpg|https://www.inaturalist.org/observations/420861918
2026-10-10|ナンヨウツバメウオ|Platax orbicularis|24.5055181435|124.2211464219|16572|0|needs_id||https://www.inaturalist.org/observations/420810575
2026-11-14|スジブダイ|Scarus rivulatus|24.4689966667|124.1457221667|4|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/775728871/medium.jpg|https://www.inaturalist.org/observations/420787346
2026-11-14|バラフエダイ|Lutjanus bohar|24.4689083333|124.1457055|4|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/775728194/medium.jpg|https://www.inaturalist.org/observations/420787136
2026-12-10|クロヘリイトヒキベラ|Cirrhilabrus cyanopleura|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762319
2026-12-10|アカネハナゴイ|Nemanthias dispar|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762318
2026-12-10|アカネハナゴイ|Nemanthias dispar|24.4210915067|124.1037347133||0|needs_id||https://www.inaturalist.org/observations/420762317
2026-12-10|アカネハナゴイ|Nemanthias dispar|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762316
2026-12-10|アカハラヤッコ|Centropyge ferrugata|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762315
2026-12-10|アサドスズメダイ|Pomacentrus lepidogenys|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762314
2026-12-10|アカハラヤッコ|Centropyge ferrugata|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762313
2026-12-10|ミヤケベラ|Labropsis xanthonota|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762312
2026-12-10|クロヘリイトヒキベラ|Cirrhilabrus cyanopleura|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762310
2026-12-10|アカハラヤッコ|Centropyge ferrugata|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762309
2026-12-10|ハナゴイ|Mirolabrichthys pascalus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762308
2026-12-10|ハナゴイ|Mirolabrichthys pascalus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762306
2026-12-10|ヒレグロスズメダイ|Pycnochromis atripes|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762305
2026-12-10|シロタスキベラ|Hologymnosus doliatus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762304
2026-12-10|シマオリハゼ|Vanderhorstia ambanoro|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762301
2026-12-10|イトカケホオカギハゼ|Ancistrogobius yoshigoui|24.4210915067|124.1037347133||0|needs_id||https://www.inaturalist.org/observations/420762297
2026-12-10|ハチマキダテハゼ|Amblyeleotris diagonalis|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762295
2026-12-10|ハチマキダテハゼ|Amblyeleotris diagonalis|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762294
2026-12-10|セグロマツカサ|Myripristis violacea|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762292
2026-12-10|ミナミギンポ|Plagiotremus rhinorhynchos|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762291
2026-12-10|コガシラベラ|Thalassoma amblycephalum|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762290
2026-12-10|オビブダイ|Scarus schlegeli|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762288
2026-12-10|ニシキキュウセン|Halichoeres biocellatus|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762287
2026-12-10|ヘラルドコガネヤッコ|Centropyge heraldi|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762285
2026-12-10|ヘラルドコガネヤッコ|Centropyge heraldi|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762283
2026-12-10|オウゴンニジギンポ|Meiacanthus atrodorsalis|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762281
2026-12-10|ツマリテングハギ|Naso brevirostris|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762280
2026-12-10|ハゲブダイ|Chlorurus spilurus|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762279
2026-12-10|ナガニザ|Acanthurus nigrofuscus|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762278
2026-12-10|タカサゴスズメダイ|Chromis weberi|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762277
2026-12-10|アマミスズメダイ|Chromis chrysura|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762276
2026-12-10|ヤイトヤッコ|Genicanthus melanospilos|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762274
2026-12-10|スミレナガハナダイ|Pseudanthias pleurotaenia|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762273
2026-12-10|スミレナガハナダイ|Pseudanthias pleurotaenia|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762272
2026-12-10|ムナテンベラダマシ|Halichoeres prosopeion|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762271
2026-12-10|ユメウメイロ|Caesio cuning|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762270
2026-12-10|スミツキベラ|Bodianus axillaris|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762269
2026-12-10|アケボノハゼ|Nemateleotris decora|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762267
2026-12-10|セナキルリスズメダイ|Chrysiptera starcki|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762265
2026-12-10|タカサゴスズメダイ|Chromis weberi|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762263
2026-12-10|ソメワケヤッコ|Centropyge bicolor|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762260
2026-12-10|ヘラルドコガネヤッコ|Centropyge heraldi|24.4400400033|124.0648909617||0|research||https://www.inaturalist.org/observations/420762259
2026-12-10|ヒレナガハギ|Zebrasoma velifer|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762257
2026-12-10|コクテンサザナミハギ|Ctenochaetus binotatus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762251
2026-12-10|ツマジロモンガラ|Sufflamen chrysopterum|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762250
2026-12-10|ムスメハギ|Sufflamen bursa|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762249
2026-12-10|ニセモンツキスズメダイ|Pomacentrus nigromarginatus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762248
2026-12-10|ロクセンフエダイ|Lutjanus quinquelineatus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762246
2026-12-10|クジャクベラ|Paracheilinus carpenteri|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762245
2026-12-10|ヒメニセモチノウオ|Pseudocheilinus evanidus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762244
2026-12-10|アオスジスズメダイ|Chrysiptera caeruleolineata|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762243
2026-12-10|ベニヒレイトヒキベラ|Cirrhilabrus rubrimarginatus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762242
2026-12-10|アオスジスズメダイ|Chrysiptera caeruleolineata|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762241
2026-12-10|ソメワケヤッコ|Centropyge bicolor|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762240
2026-12-10|アオギハゼ|Trimma caudomaculatum|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762237
2026-12-10|シリウスベニハゼ|Trimma halonevum|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762236
2026-12-10|オヨギベニハゼ|Trimma taylori|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762235
2026-12-10|ツマジロモンガラ|Sufflamen chrysopterum|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762233
2026-12-10|ヒラニザ|Acanthurus mata|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762232
2026-12-10|ナメラヤッコ|Centropyge vrolikii|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762231
2026-12-10|ハナゴイ|Mirolabrichthys pascalus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762229
2026-12-10|ヒトスジモチノウオ|Oxycheilinus unifasciatus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762228
2026-12-10|クマドリ|Balistapus undulatus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762227
2026-12-10|ツマグロサンカクハゼ|Fusigobius melacron|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762226
2026-12-10|オジロバラハタ|Variola albimarginata|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762225
2026-12-10|ヒメダテハゼ|Amblyeleotris steinitzi|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762224
2026-12-10|タテヤマベラ|Cymolutes torquatus|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762220
2026-12-10|ナカモトイロワケハゼ|Lubricogobius dinah|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762215
2026-12-10|ナカモトイロワケハゼ|Lubricogobius dinah|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762213
2026-12-10|ハタタテハゼ|Nemateleotris magnifica|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762207
2026-12-10|クロメガネスズメダイ|Pomacentrus vaiuli|24.4210915067|124.1037347133||0|research||https://www.inaturalist.org/observations/420762205
2026-12-17|ロクセンスズメダイ|Abudefduf sexfasciatus|24.4514649707|122.942802608|100|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/775497140/medium.jpg|https://www.inaturalist.org/observations/420676249
2026-04-02|クロヨシノボリ|Rhinogobius brunneus|24.490948812|124.1429375357|209|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/774788448/medium.jpg|https://www.inaturalist.org/observations/420319145
2023-07-28|バラフエダイ|Lutjanus bohar|24.4725030334|124.1692943207|6405|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/774758160/medium.jpg|https://www.inaturalist.org/observations/420304653
2023-07-29|クギベラ|Gomphosus varius|24.4950851898|124.152200103|6265|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/774757500/medium.jpg|https://www.inaturalist.org/observations/420304380
2026-12-08|ハクセイハギ|Cantherhines dumerilii|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295695
2026-12-08|アオノメハタ|Cephalopholis argus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295692
2026-12-08|ルリメイシガキスズメダイ|Plectroglyphidodon johnstonianus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295691
2026-12-08|タテガミカエルウオ|Cirripectes castaneus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295690
2026-12-08|タテガミカエルウオ|Cirripectes castaneus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295688
2026-12-08|ゴマハギ|Zebrasoma scopas|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295687
2026-12-08|シマハタタテダイ|Heniochus singularius|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295686
2026-12-08|ハナグロチョウチョウウオ|Chaetodon ornatissimus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295684
2026-12-08|フウライチョウチョウウオ|Chaetodon vagabundus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295680
2026-12-08|イシガキカエルウオ|Ecsenius yaeyamaensis|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295679
2026-12-08|セスジサンカクハゼ|Fusigobius gracilis|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295678
2026-12-08|ヒメダテハゼ|Amblyeleotris steinitzi|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295677
2026-12-08|ツマグロサンカクハゼ|Fusigobius melacron|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295675
2026-12-08|アカハチハゼ|Valenciennea strigata|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295674
2026-12-08|クギベラ|Gomphosus varius|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295671
2026-12-08|ハナミノカサゴ|Pterois volitans|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295669
2026-12-08|クロユリハゼ|Ptereleotris evides|24.45438388|124.088525435||0|needs_id||https://www.inaturalist.org/observations/420295667
2026-12-08|ミヤコテングハギ|Naso lituratus|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295666
2026-12-08|ソメワケヤッコ|Centropyge bicolor|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295665
2026-12-08|チゴベニハゼ|Trimma naudei|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295659
2026-12-08|アオギハゼ|Trimma caudomaculatum|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295652
2026-12-08|コクハンハタ|Cephalopholis sexmaculata|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295651
2026-12-08|スミレヤッコ|Centropyge venusta|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295647
2026-12-08|アオギハゼ|Trimma caudomaculatum|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295642
2026-12-08|コクテンサザナミハギ|Ctenochaetus binotatus|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295640
2026-12-08|イシガキカエルウオ|Ecsenius yaeyamaensis|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295638
2026-12-08|ナミスズメダイ|Amblyglyphidodon leucogaster|24.45438388|124.088525435||0|needs_id||https://www.inaturalist.org/observations/420295637
2026-12-08|トノサマダイ|Chaetodon speculum|24.45438388|124.088525435||0|research||https://www.inaturalist.org/observations/420295636
2026-12-08|メガネゴンベ|Paracirrhites arcatus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295631
2026-12-08|ヨコシマクロダイ|Monotaxis grandoculis|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295629
2026-12-08|イッセンタカサゴ|Pterocaesio trilineata|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295628
2026-12-08|ハゲブダイ|Chlorurus spilurus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295627
2026-12-08|ノコギリダイ|Gnathodentex aureolineatus|24.4865843483|124.1190469633||0|needs_id||https://www.inaturalist.org/observations/420295623
2026-12-08|ハクセイハギ|Cantherhines dumerilii|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295621
2026-12-08|ナンヨウマンタ|Mobula alfredi|24.5473227758|124.0296662992||1|research||https://www.inaturalist.org/observations/420295616
2026-12-08|フィリピンスズメダイ|Pomacentrus philippinus|24.4865843483|124.1190469633||0|needs_id||https://www.inaturalist.org/observations/420295615
2026-12-08|ミゾレチョウチョウウオ|Chaetodon kleinii|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295614
2026-12-08|イッテンチョウチョウウオ|Chaetodon unimaculatus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295612
2026-12-08|ニジハタ|Cephalopholis urodeta|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295608
2026-12-08|ヒレナガハギ|Zebrasoma velifer|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295607
2026-12-08|ヤセアマダイ|Malacanthus brevirostris|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295606
2026-12-08|オグロクロユリハゼ|Ptereleotris heteroptera|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295601
2026-12-08|オトメハゼ|Valenciennea puellaris|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295600
2026-12-08|ツマジロモンガラ|Sufflamen chrysopterum|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295596
2026-12-08|ホシテンス|Iniistius pavo|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295593
2026-12-08|ニシキキュウセン|Halichoeres biocellatus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295590
2026-12-08|オオモンハゲブダイ|Chlorurus bowersi|24.5868412316|124.0003714472||1|research||https://www.inaturalist.org/observations/420295589
2026-12-08|ウミヅキチョウチョウウオ|Chaetodon bennetti|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295588
2026-12-08|ニシキキュウセン|Halichoeres biocellatus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295587
2026-12-08|ホシススキベラ|Anampses twistii|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295586
2026-12-08|ミスジチョウチョウウオ|Chaetodon lunulatus|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295584
2026-12-08|コバンザメ|Echeneis naucrates|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295583
2026-12-08|ナンヨウマンタ|Mobula alfredi|24.5342357039|124.0717188863||1|research||https://www.inaturalist.org/observations/420295582
2026-12-08|イチモンジブダイ|Scarus forsteni|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295581
2026-12-08|アサドスズメダイ|Pomacentrus lepidogenys|24.4865843483|124.1190469633||0|research||https://www.inaturalist.org/observations/420295579
2026-12-08|シコクスズメダイ|Pycnochromis margaritifer|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295577
2026-12-08|ウケグチイットウダイ|Neoniphon sammara|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295572
2026-12-08|オジサン|Parupeneus multifasciatus|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295570
2026-12-08|ヒフキアイゴ|Siganus unimaculatus|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295568
2026-12-08|ヤエヤマギンポ|Salarias fasciatus|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295565
2026-12-08|ベニハゼ|Trimma caesiura|24.45579328|124.096732325||0|needs_id||https://www.inaturalist.org/observations/420295564
2026-12-08|ヒメアオギハゼ|Trimma flavatrum|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295562
2026-12-07|ヒレナガスズメダイ|Neoglyphidodon nigroris|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295558
2026-12-07|ネッタイスズメダイ|Pomacentrus moluccensis|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295557
2026-12-07|ヒレナガスズメダイ|Neoglyphidodon nigroris|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295556
2026-12-07|ニジハタ|Cephalopholis urodeta|24.45579328|124.096732325||0|needs_id||https://www.inaturalist.org/observations/420295553
2026-12-07|テングハギ|Naso unicornis|24.45579328|124.096732325||0|research||https://www.inaturalist.org/observations/420295552
2026-12-07|クロユリハゼ|Ptereleotris evides|24.4827454883|124.13395808||0|research||https://www.inaturalist.org/observations/420006148
2026-12-07|ルリホシスズメダイ|Stegastes lacrymatus|24.4827454883|124.13395808||0|research||https://www.inaturalist.org/observations/419991547
2026-12-07|エンマゴチ|Cymbacephalus beauforti|24.4827454883|124.13395808||0|research||https://www.inaturalist.org/observations/419991543
2026-12-07|ヤリカタギ|Chaetodon trifascialis|24.5768247231|124.1334873915||1|research||https://www.inaturalist.org/observations/419991542
2026-12-07|イシガキスズメダイ|Plectroglyphidodon dickii|24.4827454883|124.13395808||0|research||https://www.inaturalist.org/observations/419991541
2026-12-07|ヤシャベラ|Concholabrus fasciatus|24.4827454883|124.13395808||0|research||https://www.inaturalist.org/observations/419991529
2026-12-07|ヒメアオギハゼ|Trimma flavatrum|24.4827454883|124.13395808||0|needs_id||https://www.inaturalist.org/observations/419991522
2026-12-07|スダレチョウチョウウオ|Chaetodon ulietensis|24.4827454883|124.13395808||0|research||https://www.inaturalist.org/observations/419991521
2026-12-07|ネッタイミノカサゴ|Pteropterus antennatus|24.4746544933|124.1154278017||0|needs_id||https://www.inaturalist.org/observations/419991518
2026-12-07|ルリスズメダイ|Chrysiptera cyanea|24.4746544933|124.1154278017||0|research||https://www.inaturalist.org/observations/419991517
2026-12-07|ベンケイハゼ|Priolepis cincta|24.4746544933|124.1154278017||0|needs_id||https://www.inaturalist.org/observations/419991512
2026-12-07|ハシナガウバウオ|Diademichthys lineatus|24.4746544933|124.1154278017||0|research||https://www.inaturalist.org/observations/419991511
2026-12-06|フタイロサンゴハゼ|Gobiodon quinquestrigatus|24.4746544933|124.1154278017||0|needs_id||https://www.inaturalist.org/observations/419991509
2026-12-06|フタイロカエルウオ|Ecsenius bicolor|24.4746544933|124.1154278017||0|research||https://www.inaturalist.org/observations/419991508
2026-12-06|フタイロサンゴハゼ|Gobiodon quinquestrigatus|24.4746544933|124.1154278017||0|needs_id||https://www.inaturalist.org/observations/419991507
2026-12-06|パンダダルマハゼ|Paragobiodon lacunicola|24.4746544933|124.1154278017||0|research||https://www.inaturalist.org/observations/419991502
2026-12-10|ヤッコエイ|Neotrygon yakkoei|24.4202296185|124.1000252454|678|0|needs_id||https://www.inaturalist.org/observations/419991388
2026-08-29|カワスズメ|Oreochromis mossambicus|24.3982681949|124.1670579066|235|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/773994857/medium.jpg|https://www.inaturalist.org/observations/419953090
2026-12-06|イナズマタテガミカエルウオ|Cirripectes stigmaticus|24.4564021917|124.0794219217||0|needs_id||https://www.inaturalist.org/observations/419914927
2026-12-06|ナンヨウマンタ|Mobula alfredi|24.5164696365|124.176293986||1|research||https://www.inaturalist.org/observations/419914925
2026-12-06|ハゲブダイ|Chlorurus spilurus|24.4564021917|124.0794219217||0|needs_id||https://www.inaturalist.org/observations/419914923
2026-12-06|ホシゴンベ|Paracirrhites forsteri|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419914920
2026-12-06|ナンヨウマンタ|Mobula alfredi|24.5804968179|124.1017854036||1|research||https://www.inaturalist.org/observations/419914919
2026-12-06|ナンヨウマンタ|Mobula alfredi|24.5390216295|124.175021039||1|research||https://www.inaturalist.org/observations/419914918
2026-12-06|ナンヨウマンタ|Mobula alfredi|24.5637229998|124.1981869572||1|research||https://www.inaturalist.org/observations/419914914
2026-12-06|チョウチョウウオ|Chaetodon auripes|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419914912
2026-12-06|フタイロカエルウオ|Ecsenius bicolor|24.4564021917|124.0794219217||0|needs_id||https://www.inaturalist.org/observations/419914910
2026-12-06|スミツキトノサマダイ|Chaetodon plebeius|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419914909
2026-12-06|フィリピンスズメダイ|Pomacentrus philippinus|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419914908
2026-12-06|クギベラ|Gomphosus varius|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419914905
2026-12-06|ルリホシスズメダイ|Stegastes lacrymatus|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419914903
2026-12-06|イシガキカエルウオ|Ecsenius yaeyamaensis|24.4564021917|124.0794219217||0|needs_id||https://www.inaturalist.org/observations/419914897
2026-12-06|レモンスズメダイ|Chrysiptera rex|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419914896
2026-12-06|クロユリハゼ|Ptereleotris evides|24.4564021917|124.0794219217||0|needs_id||https://www.inaturalist.org/observations/419840454
2026-12-06|テンクロスジギンポ|Plagiotremus tapeinosoma|24.4564021917|124.0794219217||0|needs_id||https://www.inaturalist.org/observations/419840441
2026-12-06|テングカワハギ|Oxymonacanthus longirostris|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419840439
2026-12-06|クギベラ|Gomphosus varius|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419840434
2026-12-06|ヒレナガスズメダイ|Neoglyphidodon nigroris|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419840433
2026-12-06|オウゴンニジギンポ|Meiacanthus atrodorsalis|24.4564021917|124.0794219217||0|needs_id||https://www.inaturalist.org/observations/419840432
2026-12-06|サザナミハギ|Ctenochaetus striatus|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419840427
2026-12-06|メガネスズメダイ|Pomacentrus bankanensis|24.4564021917|124.0794219217||0|needs_id||https://www.inaturalist.org/observations/419840424
2026-12-06|ミスジチョウチョウウオ|Chaetodon lunulatus|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419840423
2026-12-06|サザナミハギ|Ctenochaetus striatus|24.4564021917|124.0794219217||0|research||https://www.inaturalist.org/observations/419840422
2026-12-06|ノコギリダイ|Gnathodentex aureolineatus|24.487746575|124.1184211933||0|needs_id||https://www.inaturalist.org/observations/419840421
2026-12-06|スミツキトノサマダイ|Chaetodon plebeius|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419840419
2026-12-06|シマキンチャクフグ|Canthigaster valentini|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419840418
2026-12-06|ヒレナガスズメダイ|Neoglyphidodon nigroris|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419840417
2026-12-06|アカハラヤッコ|Centropyge ferrugata|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419840416
2026-12-06|オジサン|Parupeneus multifasciatus|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419840414
2026-12-06|ノドグロベラ|Macropharyngodon meleagris|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838641
2026-12-06|オオモンハゲブダイ|Chlorurus bowersi|24.4042487534|124.1809008549||1|research||https://www.inaturalist.org/observations/419838640
2026-12-06|ギチベラ|Epibulus insidiator|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838639
2026-12-06|クロユリハゼ|Ptereleotris evides|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838637
2026-12-06|セジロノドグロベラ|Macropharyngodon negrosensis|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838636
2026-12-06|チゴベニハゼ|Trimma naudei|24.487746575|124.1184211933||0|needs_id||https://www.inaturalist.org/observations/419838631
2026-12-06|キンセンハゼ|Koumansetta hectori|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838630
2026-12-06|カタボシオオモンハゼ|Gnatholepis cauerensis|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838627
2026-12-06|アオイソハゼ|Eviotops prasites|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838626
2026-12-06|アオギハゼ|Trimma caudomaculatum|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838623
2026-12-06|ニセネッタイスズメダイ|Pomacentrus amboinensis|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838622
2026-12-06|テンジクイサキ|Kyphosus cinerascens|24.487746575|124.1184211933||0|research||https://www.inaturalist.org/observations/419838621
2026-12-06|ハコベラ|Thalassoma quinquevittatum|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838618
2026-12-06|ルリホシスズメダイ|Stegastes lacrymatus|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838615
2026-12-06|ロクセンスズメダイ|Abudefduf sexfasciatus|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838614
2026-12-06|バラハタ|Variola louti|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838613
2026-12-06|クロユリハゼ|Ptereleotris evides|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838611
2026-12-06|アカハラヤッコ|Centropyge ferrugata|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838610
2026-12-05|ヘラルドコガネヤッコ|Centropyge heraldi|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838607
2026-12-05|クレナイニセスズメ|Pictichromis porphyrea|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838603
2026-12-05|ムスメハギ|Sufflamen bursa|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838601
2026-12-05|ハタタテハゼ|Nemateleotris magnifica|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838600
2026-12-05|オグロクロユリハゼ|Ptereleotris heteroptera|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838599
2026-12-05|ゴマチョウチョウウオ|Chaetodon citrinellus|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838596
2026-12-05|セナスジベラ|Thalassoma hardwicke|24.4555201567|124.0960777217||0|research||https://www.inaturalist.org/observations/419838595
2026-12-05|ナンヨウマンタ|Mobula alfredi|24.4722495142|124.0674352264|122|1|research||https://www.inaturalist.org/observations/419620434
2026-12-05|オニイトマキエイ|Mobula birostris|24.5276248863|124.1457747226|122|1|research||https://www.inaturalist.org/observations/419620433
2026-12-05|ゴマチョウチョウウオ|Chaetodon citrinellus|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620432
2026-12-05|シコクスズメダイ|Pycnochromis margaritifer|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620428
2026-12-05|フタイロカエルウオ|Ecsenius bicolor|24.4876799114|124.1194831247|122|0|needs_id||https://www.inaturalist.org/observations/419620427
2026-12-05|メガネゴンベ|Paracirrhites arcatus|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620425
2026-12-05|クロメガネスズメダイ|Pomacentrus vaiuli|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620423
2026-12-05|フィリピンスズメダイ|Pomacentrus philippinus|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620421
2026-12-05|ミヤケベラ|Labropsis xanthonota|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620419
2026-12-05|イナズマタテガミカエルウオ|Cirripectes stigmaticus|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620416
2026-12-05|クギベラ|Gomphosus varius|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620415
2026-12-05|イナズマタテガミカエルウオ|Cirripectes stigmaticus|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620414
2026-12-05|シロオビブダイ|Scarus spinus|24.4876799114|124.1194831247|122|0|research||https://www.inaturalist.org/observations/419620412
2026-12-05|パンダダルマハゼ|Paragobiodon lacunicola|24.4731995917|124.11764679||0|research||https://www.inaturalist.org/observations/419620410
2026-12-05|ルリスズメダイ|Chrysiptera cyanea|24.4731995917|124.11764679||0|research||https://www.inaturalist.org/observations/419620408
2026-12-05|マルクチヒメジ|Parupeneus cyclostomus|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620403
2026-12-05|クロモンガラ|Melichthys vidua|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620402
2026-12-05|ニラミギンポ|Ecsenius namiyei|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620400
2026-12-05|ホシゴンベ|Paracirrhites forsteri|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620396
2026-12-05|ノドグロベラ|Macropharyngodon meleagris|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620394
2026-12-05|サザナミハギ|Ctenochaetus striatus|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620393
2026-12-05|ソラスズメダイ|Pomacentrus coelestis|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620389
2026-12-05|クビアカハゼ|Amblyeleotris wheeleri|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620387
2026-12-05|アカハチハゼ|Valenciennea strigata|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620384
2026-12-05|イシガキスズメダイ|Plectroglyphidodon dickii|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620380
2026-12-05|ヒメスズメダイ|Pycnochromis vanderbilti|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620379
2026-12-05|イシガキスズメダイ|Plectroglyphidodon dickii|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620378
2026-12-05|フエヤッコダイ|Forcipiger flavissimus|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620377
2026-12-05|イッテンチョウチョウウオ|Chaetodon unimaculatus|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620376
2026-12-05|シマキンチャクフグ|Canthigaster valentini|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620375
2026-12-05|ギチベラ|Epibulus insidiator|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620373
2026-12-05|ヒメゴンベ|Cirrhitichthys oxycephalus|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620371
2026-12-05|ヒレグロベラ|Bodianus loxozonus|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620370
2026-12-05|ソラスズメダイ|Pomacentrus coelestis|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620369
2026-12-05|シテンヤッコ|Apolemichthys trimaculatus|24.4562928117|124.1826740983||0|research||https://www.inaturalist.org/observations/419620366
2026-12-05|シコクスズメダイ|Pycnochromis margaritifer|24.4534485217|124.1816429567||0|research||https://www.inaturalist.org/observations/419620364
2026-12-05|ヒメゴンベ|Cirrhitichthys oxycephalus|24.4534485217|124.1816429567||0|research||https://www.inaturalist.org/observations/419620362
2026-12-05|コガネキュウセン|Halichoeres chrysus|24.4534485217|124.1816429567||0|research||https://www.inaturalist.org/observations/419620358
2026-12-05|ベンケイハゼ|Priolepis cincta|24.4534485217|124.1816429567||0|needs_id||https://www.inaturalist.org/observations/419620352
2026-12-05|ニジハタ|Cephalopholis urodeta|24.4534485217|124.1816429567||0|research||https://www.inaturalist.org/observations/419620347
2026-12-05|ベンケイハゼ|Priolepis cincta|24.4534485217|124.1816429567||0|needs_id||https://www.inaturalist.org/observations/419620341
2026-12-06|ハナミノカサゴ|Pterois volitans|24.5936383705|124.3921310531|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772624583/medium.jpg|https://www.inaturalist.org/observations/419261262
2026-12-06|アカハチハゼ|Valenciennea strigata|24.5353187331|124.3359779997|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772624581/medium.jpg|https://www.inaturalist.org/observations/419261261
2026-12-06|アオノメハタ|Cephalopholis argus|24.4685906548|124.3606393659|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623871/medium.jpg|https://www.inaturalist.org/observations/419260989
2026-12-06|ムラサメモンガラ|Rhinecanthus aculeatus|24.5573516756|124.3624680491|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623864/medium.jpg|https://www.inaturalist.org/observations/419260988
2026-12-06|ギンユゴイ|Kuhlia mugil|24.5389085387|124.2159444281|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623862/medium.jpg|https://www.inaturalist.org/observations/419260987
2026-12-06|チョウハン|Chaetodon lunula|24.5448529069|124.2826057658|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623855/medium.jpg|https://www.inaturalist.org/observations/419260986
2026-12-06|セナスジベラ|Thalassoma hardwicke|24.5039441902|124.3851503114|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623847/medium.jpg|https://www.inaturalist.org/observations/419260985
2026-12-06|ツユベラ|Coris gaimard|24.5198346455|124.3162282079|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623844/medium.jpg|https://www.inaturalist.org/observations/419260984
2026-12-06|カンムリベラ|Coris aygula|24.4903297397|124.2221796963|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623845/medium.jpg|https://www.inaturalist.org/observations/419260983
2026-12-06|シマハギ|Acanthurus triostegus|24.461981423|124.2470150312|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623838/medium.jpg|https://www.inaturalist.org/observations/419260981
2026-12-06|フウライチョウチョウウオ|Chaetodon vagabundus|24.4430663087|124.254731797|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623836/medium.jpg|https://www.inaturalist.org/observations/419260979
2026-12-06|イチモンジブダイ|Scarus forsteni|24.573864886|124.2400292301|18840|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772623834/medium.jpg|https://www.inaturalist.org/observations/419260978
2023-07-29|ムスメハギ|Sufflamen bursa|24.4700029606|124.1837145432|7933|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/772287646/medium.jpg|https://www.inaturalist.org/observations/419099262
2026-12-07|ミナミトビハゼ|Periophthalmus argentilineatus|24.4485728933|124.1340066383||0|research||https://www.inaturalist.org/observations/419088803
2026-12-07|ミナミトビハゼ|Periophthalmus argentilineatus|24.4485728933|124.1340066383||0|needs_id||https://www.inaturalist.org/observations/419088802
2026-06-15|ミナミトビハゼ|Periophthalmus argentilineatus|24.4062738783|124.1754439473|28469|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/771888812/medium.jpg|https://www.inaturalist.org/observations/418907181
2026-06-14|ロクセンスズメダイ|Abudefduf sexfasciatus|24.4062738783|124.1754439473|28469|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/771885835/medium.jpg|https://www.inaturalist.org/observations/418905798
2026-06-14|ネズスズメダイ|Chrysiptera glauca|24.4062738783|124.1754439473|28469|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/771885607/medium.jpg|https://www.inaturalist.org/observations/418905702
2026-06-14|シマハギ|Acanthurus triostegus|24.4062738783|124.1754439473|28469|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/771883661/medium.jpg|https://www.inaturalist.org/observations/418904775
2025-09-04|シマヨシノボリ|Rhinogobius nagoyae|24.4824951126|124.3309918684|4|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/771429820/medium.jpg|https://www.inaturalist.org/observations/418680918
2026-12-03|オウゴンニジギンポ|Meiacanthus atrodorsalis|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553759
2026-12-03|ニジハタ|Cephalopholis urodeta|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553757
2026-12-03|イシガキカエルウオ|Ecsenius yaeyamaensis|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553753
2026-12-03|ルリヤッコ|Centropyge bispinosa|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553752
2026-12-03|ハゲブダイ|Chlorurus spilurus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553751
2026-12-03|レモンスズメダイ|Chrysiptera rex|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553745
2026-12-03|ヨコシマクロダイ|Monotaxis grandoculis|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553744
2026-12-03|タテガミカエルウオ|Cirripectes castaneus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553743
2026-12-03|イッテンチョウチョウウオ|Chaetodon unimaculatus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553738
2026-12-03|メガネゴンベ|Paracirrhites arcatus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553736
2026-12-03|ルリスズメダイ|Chrysiptera cyanea|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553734
2026-12-03|サラサハゼ|Amblygobius phalaena|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553731
2026-12-03|ミスジリュウキュウスズメダイ|Dascyllus aruanus|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553729
2026-12-03|クロメガネスズメダイ|Pomacentrus vaiuli|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553725
2026-12-03|アカハラヤッコ|Centropyge ferrugata|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553724
2026-12-03|ルリホシスズメダイ|Stegastes lacrymatus|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553723
2026-12-03|ユカタハタ|Cephalopholis miniata|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553719
2026-12-03|ハタタテハゼ|Nemateleotris magnifica|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553718
2026-12-03|チゴベニハゼ|Trimma naudei|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553712
2026-12-03|オヨギイソハゼ|Eviotops bifasciatus|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553710
2026-12-03|キンセンハゼ|Koumansetta hectori|24.4737244117|124.1152200467||0|research||https://www.inaturalist.org/observations/418553706
2026-12-03|シロブチハタ|Epinephelus maculatus|24.4737244117|124.1152200467||0|needs_id||https://www.inaturalist.org/observations/418553705
2026-12-03|ハマクマノミ|Amphiprion frenatus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553704
2026-12-03|ナガレサンゴ|Leptoria phrygia|24.4901037814|124.1671854571||1|research||https://www.inaturalist.org/observations/418553699
2026-12-03|ミスジチョウチョウウオ|Chaetodon lunulatus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553698
2026-12-03|クレナイニセスズメ|Pictichromis porphyrea|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553694
2026-12-03|サザナミハギ|Ctenochaetus striatus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553693
2026-12-03|タテガミカエルウオ|Cirripectes castaneus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553691
2026-12-03|クギベラ|Gomphosus varius|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553688
2026-12-03|ヒフキアイゴ|Siganus unimaculatus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553687
2026-12-03|シコクスズメダイ|Pycnochromis margaritifer|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553686
2026-12-03|オオモンハゲブダイ|Chlorurus bowersi|24.5718379812|124.0294202553||1|research||https://www.inaturalist.org/observations/418553685
2026-12-03|サザナミハギ|Ctenochaetus striatus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553684
2026-12-03|ニセモチノウオ|Pseudocheilinus hexataenia|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553683
2026-12-03|ミヤコテングハギ|Naso lituratus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553682
2026-12-03|セグロチョウチョウウオ|Chaetodon ephippium|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553681
2026-12-03|クロメガネスズメダイ|Pomacentrus vaiuli|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553680
2026-12-03|トゲチョウチョウウオ|Chaetodon auriga|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553677
2026-12-03|シコクスズメダイ|Pycnochromis margaritifer|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553676
2026-12-03|クロメガネスズメダイ|Pomacentrus vaiuli|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553675
2026-12-03|メガネゴンベ|Paracirrhites arcatus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553673
2026-12-03|フィリピンスズメダイ|Pomacentrus philippinus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553672
2026-12-03|ナミダクロハギ|Acanthurus japonicus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553669
2026-12-03|アサドスズメダイ|Pomacentrus lepidogenys|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553668
2026-12-03|ナガニザ|Acanthurus nigrofuscus|24.4871580883|124.1184065117||0|research||https://www.inaturalist.org/observations/418553667
2026-12-03|マトフエフキ|Lethrinus harak|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553666
2026-12-03|ヒメダテハゼ|Amblyeleotris steinitzi|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553665
2026-12-03|キンギョハナダイ|Pseudanthias nobilis|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553663
2026-12-03|レモンスズメダイ|Chrysiptera rex|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553662
2026-12-03|クサビベラ|Choerodon anchorago|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553659
2026-12-03|ヒレグロベラ|Bodianus loxozonus|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553658
2026-12-03|ヒメアイゴ|Siganus virgatus|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553656
2026-12-03|ヒメクロイトハゼ|Valenciennea parva|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553655
2026-12-03|ノコギリハギ|Paraluteres prionurus|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553654
2026-12-03|ニセネッタイスズメダイ|Pomacentrus amboinensis|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553652
2026-12-03|クマドリ|Balistapus undulatus|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553650
2026-12-03|ヒメアイゴ|Siganus virgatus|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553649
2026-12-03|オビブダイ|Scarus schlegeli|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553648
2026-12-03|ホシゴンベ|Paracirrhites forsteri|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553646
2026-12-03|ツマジロモンガラ|Sufflamen chrysopterum|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553645
2026-12-03|ネズミフグ|Diodon hystrix|24.4741371283|124.1143048267||0|research||https://www.inaturalist.org/observations/418553644
2026-03-22|ヒナハゼ|Redigobius bikolanus|24.4242416667|124.1290278333|2|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/771082556/medium.jpg|https://www.inaturalist.org/observations/418506993
2026-03-23|キンセンイシモチ|Ostorhinchus properuptus|24.499045|124.2304466667|3|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/771081581/medium.jpg|https://www.inaturalist.org/observations/418506309
2026-03-26|アミキカイウツボ|Uropterygius micropterus|24.2845209443|124.1654840878|250|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/771080104/medium.jpg|https://www.inaturalist.org/observations/418505596
2025-09-02|シマスズメダイ|Abudefduf sordidus|24.3314283333|124.1844116667|4|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/771078771/medium.jpg|https://www.inaturalist.org/observations/418504949
2025-09-02|ギンユゴイ|Kuhlia mugil|24.3311116667|124.1836|7|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/771078103/medium.jpg|https://www.inaturalist.org/observations/418504649
2025-09-04|オオクチユゴイ|Kuhlia rupestris|24.4921366667|124.2432166667|16|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/771077243/medium.jpg|https://www.inaturalist.org/observations/418504298
2025-09-04|ミナミトビハゼ|Periophthalmus argentilineatus|24.49788|124.2337116667|3|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/770423265/medium.jpg|https://www.inaturalist.org/observations/418181230
2026-03-22|コトヒキ|Terapon jarbua|24.4026431381|124.2002890366|3|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/770226590/medium.jpg|https://www.inaturalist.org/observations/418082848
2026-07-20|シズクキカイウツボ|Uropterygius marmoratus|24.4336193951|123.029506359|3|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/770226325/medium.jpg|https://www.inaturalist.org/observations/418082685
2026-03-23|タイワンメナダ|Moolgarda seheli|24.5698887356|124.3578405104|215|1|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/770213370/medium.jpg|https://www.inaturalist.org/observations/418075845
2026-04-15|キミオコゼ|Pteropterus radiatus|24.4725083333|123.003175|3|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/770209814/medium.jpg|https://www.inaturalist.org/observations/418073884
2026-11-28|ツムギハゼ|Yongeichthys nebulosus|24.4669730992|124.3194119869|4|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/770136169/medium.jpg|https://www.inaturalist.org/observations/418040215
2026-11-28|ミナミトビハゼ|Periophthalmus argentilineatus|24.5370881671|124.3664182508|244|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/770135970/medium.jpg|https://www.inaturalist.org/observations/418040121
2026-11-14|ツノダシ|Zanclus cornutus|24.4688716667|124.1453555|4|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/769879281/medium.jpg|https://www.inaturalist.org/observations/417908706
2026-11-03|ホシマダラハゼ|Ophiocara porocephalum|24.5324143399|122.8700218663|30069|1|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/769848990/medium.jpg|https://www.inaturalist.org/observations/417891217
2026-11-01|クモマダラハゼ|Ophiocara gigas|24.4211716098|122.8773772575|30069|1|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/769847905/medium.jpg|https://www.inaturalist.org/observations/417891207
2026-11-01|クロホシマンジュウダイ|Scatophagus argus|24.464437566|122.9775560865|30069|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/769845643/medium.jpg|https://www.inaturalist.org/observations/417891205
2026-11-14|ボラ|Mugil cephalus|24.2696984225|123.8707393638|16|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/769347960/medium.jpg|https://www.inaturalist.org/observations/417643982
2026-11-15|オオウナギ|Anguilla marmorata|24.2696072549|123.8703405912|35|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/768322058/medium.jpg|https://www.inaturalist.org/observations/417129346
2026-09-12|ワモンフグ|Arothron reticularis|24.3590583|124.2105655||0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/767874399/medium.jpg|https://www.inaturalist.org/observations/416906597
2026-09-10|アマミイシモチ|Fibramia amboinensis|24.3561769709|124.2128124833|947|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/767871523/medium.jpg|https://www.inaturalist.org/observations/416905127
2026-09-06|オニハタタテダイ|Heniochus monoceros|24.3385651819|124.1534614788|523|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/767866191/medium.jpg|https://www.inaturalist.org/observations/416902787
2026-09-11|ホソスジナミダテンジクダイ|Nectamia fusca|24.3376708096|124.153356141|174|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/767865243/medium.jpg|https://www.inaturalist.org/observations/416902419
2026-09-11|ミスジアカヒレイシモチ|Pristicon trimaculatus|24.3381094751|124.1536812407|597|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/767864832/medium.jpg|https://www.inaturalist.org/observations/416902093
2026-09-11|ミナミフトスジイシモチ|Ostorhinchus nigrofasciatus|24.3375347541|124.1532620795|173|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/767864163/medium.jpg|https://www.inaturalist.org/observations/416901579
2026-09-11|シボリ|Fowleria variegata|24.3374083981|124.1534662868|347|0|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/767863198/medium.jpg|https://www.inaturalist.org/observations/416901140
2026-09-03|ナンヨウツバメウオ|Platax orbicularis|24.3481162493|124.1427407786|49|0|research|https://inaturalist-open-data.s3.amazonaws.com/photos/767852970/medium.jpg|https://www.inaturalist.org/observations/416896137
2026-11-22|タナバタウオ|Plesiops coeruleolineatus|24.3016600135|124.1503366077|5|1|needs_id|https://inaturalist-open-data.s3.amazonaws.com/photos/766349077/medium.jpg|https://www.inaturalist.org/observations/416144793
2026-11-22|ミナミフトスジイシモチ|Ostorhinchus nigrofasciatus|24.3747430165|124.0057637601|6|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/766349005/medium.jpg|https://www.inaturalist.org/observations/416144740
2026-11-22|ホシエビス|Sargocentron punctatissimum|24.2619100294|124.0899383021|11|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/766348901/medium.jpg|https://www.inaturalist.org/observations/416144702
2026-11-21|カマヒレマツゲハゼ|Oxyurichthys cornutus|24.4682958743|124.3703063415|3|1|research|https://inaturalist-open-data.s3.amazonaws.com/photos/766348820/medium.jpg|https://www.inaturalist.org/observations/416144666
"""

SHALLOW_SIGHT = ("シュノーケル","浅","干潮","リーフ上","最大8m","最大10m","5m","7〜8m","8m前後","最大13m")

SHALLOW_WORDS = ("サーフ","浅","シャロー","干潟","河口","リーフ","砂浜","ビーチ","フラット","立ち込み","汽水","マングローブ")

# 来歴: どこから・どう取ってきたか（アプリのカードに出す）
VIA = {
    AN: ("釣果投稿サイトの公開投稿", "一次", "ブラウザで一覧と投稿を読んで記録"),
    SH: ("釣具店ブログの検量記録", "一次", "ブログの RSS とページを読んで記録"),
    AQ: ("ダイビングショップのログ", "一次", "ブログの記事を読んで記録"),
    PN: ("ダイビングショップのログ", "一次", "ブログの記事を読んで記録"),
    MD: ("ダイビング誌のスポットガイド", "二次", "ガイドの記事を読んで記録（日付なしの定番情報）"),
    "iNaturalist": ("市民科学の観察記録（iNaturalist）", "一次", "iNaturalist の公開 API で八重山の範囲を毎週自動取得"),
    RS: ("新聞の釣り情報欄", "二次", "新聞サイトの記事を読んで記録"),
}
def provenance(r):
    src = r["source"]
    if src in VIA:
        kind, hand, how = VIA[src]
    elif src.startswith(("X（", "Instagram", "Facebook")):
        kind, hand, how = ("SNS の公開投稿", "一次", "ウェブ検索で見つけた公開投稿を読んで記録")
    elif src.startswith("YouTube"):
        kind, hand, how = ("YouTube 動画", "一次", "ウェブ検索で見つけた動画の題名・説明から記録")
    else:
        kind, hand, how = ("ブログ・店のサイト", "一次", "ウェブ検索で見つけた記事を読んで記録")
    if r["spot"]:
        sp = SPOTS[r["spot"]]
        loc = ("座標あり（観察者の GPS）" if r["spot"].startswith("inat_") else "場所ほぼ確定" if sp[3] == "high" else "地名・ポイント名レベル") + "：" + (r["basis"] or "本文の地名から")
    else:
        loc = "エリアだけ（" + (r["basis"] or "本文に細かい場所がない") + "）"
    return {"src_kind": kind, "hand": hand, "via": how, "loc": loc}

def _km(a, b, c, d):
    import math
    return math.hypot((a - c) * 111.0, (b - d) * 111.0 * math.cos(math.radians(a)))

def inat_area(lat, lng):
    """the smallest 八重山 area circle that holds the point, else the nearest one"""
    ys = [(k, v) for k, v in AREAS.items() if v[4] == "八重山"]
    inside = [(v[3], k) for k, v in ys if _km(lat, lng, v[1], v[2]) <= v[3]]
    if inside:
        return min(inside)[1]
    return min((_km(lat, lng, v[1], v[2]), k) for k, v in ys)[1]

def inat_records(start):
    out = []
    for line in (l for l in INAT.strip().splitlines() if l.strip()):
        d, sp, sci, lat, lng, acc, obs, grade, photo, url = [x.strip() for x in line.split("|")]
        lat, lng = float(lat), float(lng)
        area = inat_area(lat, lng)
        accm = float(acc) if acc else None
        spot = None
        if obs != "1" and (accm is None or accm <= 1000):
            spot = "inat_%.3f_%.3f" % (lat, lng)
            if spot not in SPOTS:
                SPOTS[spot] = ("iNaturalist 観察地点（%.3f, %.3f）" % (lat, lng), round(lat, 4), round(lng, 4),
                               "high" if accm is not None and accm <= 100 else "mid", area)
        g = {"research": "研究用グレード（ほかの人が同定を確認）", "needs_id": "同定待ち"}.get(grade, grade)
        if obs == "1":
            where = "観察者が位置をぼかして公開（約 20km 四方のどこか）"
        elif accm is None:
            where = "観察者の座標（誤差の記載なし）"
        else:
            where = "観察者の座標（誤差 %d m）" % accm
        r = {"id": start + len(out) + 1, "date": d, "species": sp, "sci": sci, "size": "", "area": area, "spot": spot,
             "source": INAT_SRC, "url": url, "note": g, "kind": "sighting", "photo": photo or None, "bg": None,
             "shallow": False, "basis": where}
        r["key"] = hashlib.sha1(f"I|{url}|{sp}".encode()).hexdigest()[:10]
        out.append(r)
    return out

def build():
    recs = []
    seen_url = set()
    for i, line in enumerate(l for l in RECORDS.strip().splitlines() if l.strip()):
        p = line.split("|")
        assert len(p) == 8, line
        d, sp, sz, area, spot, src, url, note = [x.strip() for x in p]
        assert area in AREAS, line
        assert (not spot) or spot in SPOTS, line
        if spot: assert SPOTS[spot][4] == area, line
        r = {"id": i + 1, "date": d, "species": sp, "size": sz, "area": area,
             "spot": spot or None, "source": src, "url": url, "note": note}
        ex = EXTRA.get(url, {})
        r["key"] = hashlib.sha1(f"{url}|{d}|{sp}|{sz}".encode()).hexdigest()[:10]
        r["photo"] = ex.get("photo"); r["bg"] = ex.get("bg")
        r["shallow"] = bool(ex.get("shallow") or any(w in note for w in SHALLOW_WORDS))
        r["basis"] = ex.get("basis") or ("店の検量記録の「漁場」欄" if src == SH else ("投稿文・記事本文" if spot else None))
        r["kind"] = "catch"
        recs.append(r)
    for line in (l for l in SIGHTINGS.strip().splitlines() if l.strip()):
        p = line.split("|")
        assert len(p) == 8, line
        d, sps, area, spot, src, url, note, img = [x.strip() for x in p]
        assert area in AREAS, line
        assert (not spot) or spot in SPOTS, line
        if spot: assert SPOTS[spot][4] == area, line
        for sp in [x.strip() for x in sps.split("、") if x.strip()]:
            r = {"id": len(recs) + 1, "date": d, "species": sp, "size": "", "area": area,
                 "spot": spot or None, "source": src, "url": url, "note": note, "kind": "sighting"}
            r["key"] = hashlib.sha1(f"S|{url}|{d}|{sp}|{note}".encode()).hexdigest()[:10]
            r["photo"] = (img if img.startswith("https://") else AQIMG + img) if img else None
            r["bg"] = None
            r["shallow"] = any(w in note for w in SHALLOW_SIGHT)
            r["basis"] = ("ダイビングポイント名（ボートで潜る場所なので位置はだいたい）" if spot else None)
            recs.append(r)
    recs += inat_records(len(recs))
    for r in recs:
        r.update(provenance(r))
    keys = [r["key"] for r in recs]
    assert len(keys) == len(set(keys)), "duplicate key"
    out = {
        "updated": "2026-12-28",
        "areas": {k: {"name": v[0], "lat": v[1], "lng": v[2], "radius_km": v[3], "group": v[4]} for k, v in AREAS.items()},
        "spots": {k: {"name": v[0], "lat": v[1], "lng": v[2], "precision": v[3], "area": v[4]} for k, v in SPOTS.items()},
        "records": recs,
        "cats": CATS,
        "taxa": taxa_for(sorted({r["species"] for r in recs}), {r["species"]: r.get("sci") for r in recs if r.get("sci")}),
    }
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "catches.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    # the depth-map app (repository root) reads a compact copy
    app = os.path.join(here, "..", "data", "fish.json")
    if os.path.isdir(os.path.dirname(app)):
        with open(app, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(len(recs), "records", sum(r["kind"]=="sighting" for r in recs), "sightings")

if __name__ == "__main__":
    build()
