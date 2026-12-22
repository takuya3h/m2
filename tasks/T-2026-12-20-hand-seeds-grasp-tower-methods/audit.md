
### gpu-acquire（2026-12-20 19:35:06 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-20 19:35:05 JST 〜 2026-12-20 19:35:06 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 2038248（解放を確かめた（GPU0 の memory.used 16 MiB）） / GPU1 pid 2038285（解放を確かめた（GPU1 の memory.used 16 MiB））
```

### hinton の追加（2026-12-21、利用者の指示。契約の 2 章に無い台なので逸脱）

- 利用者の指示: hinton（RTX A5000 24 GB ×3）で実験を回し、台の差を測る。鍵が無ければ作ってよい。
- 鍵: `~/.ssh/id_ed25519_hinton`（.pub とも）を andrew に作り、利用者がパスワードを入れて公開鍵を hinton へ登録した。`~/.ssh/config` と既存の `known_hosts` は変えていない（host の鍵は `$G/setup/known_hosts_hinton` に固定）。
- hinton に作ったもの: `~/slocal2/stage2pilot_store/` の下だけ（`grasp_tower_methods/` の code・env・inputs・signals・ann・ckpt/ref・setup・runs・logs・queue・bench・wandb、`grasp_hand_towers_tool15/inputs/swinl/`、`hand_mask_methods/weights/dinov3-…/`）。既存の `~/slocal2/m2`（exp/hinton、6569337e、変更なし）、OS の package、ほかのプロセスには触れていない。
- 送っていないもの: test の動画のフレーム（画像 13,362 枚の名前で 0 枚と確認）、`.env`、`.env.gpg`、鍵、token。
- 照合: 信号・注釈・重み 19 本の sha256 が一致。画像は名前と大きさの一覧の hash が一致。学習のコード 19 本は andrew の base の run と sha256 が一致。
- 仮想環境は andrew の `.venv` の写しを `$G/env/venv` に置き、python 本体と libGL ほか 10 本の共有ライブラリも `$G/env` に置いて使う（OS には入れていない）。
- GPU 0 の起動の仕掛けは、待つ相手を名前で探したため自分自身に当たって終わらなかった。自分が起動した pid 6438 だけを止め、採点の pid 2101 の終わりを待つ形で掛け直した。GPU 1・2 の学習には触れていない。
- 1 本を 3 枚に分ける形への切り替え（利用者の指示、2026-12-21 21:11）: 同じ seed の 3 本（hinton0・1・2）を 1 epoch 目の途中で止めた（自分が始めたものだけを pid と引数で確かめて止めた。記録は残し、値は使わない）。親を止めても残った DataLoader の worker 24 個も、同じ引数で親が無いものだけを止めた。
- 分け方: 1 回の更新は 1 枚のときと同じ 8 枚。2 枚ずつ 4 回のうち 3 回を GPU 0〜2 に 1 つずつ、残る 1 回の 2 枚を GPU 0 と 1 に 1 枚ずつ分け、loss の分母を 2 枚まとめた値に直して足す（`gtm_ddp.py`、GTM_WORLD=3。2 枚の動きは変えていない）。勾配は 1 枚で計算したものと相対差 0.0007、分母を直さない対照は 0.10（records/hinton.json）。
- hinton も NCCL の P2P は使えない（有効だと all_reduce が 40 秒で終わらない）。andrew と同じく NCCL_P2P_DISABLE=1 にする。
- hinton を残りの条件に使う（利用者の指示「もしhintonでも余り誤差無かったら、残りはhintonも使って並行でやる」、2026-12-21）: 規則を先に records/hinton_rule.json に書き、5 epoch 目（2026-12-22 00:14）で当てた。差の平均が 2 標準誤差の内だったので、G-7・G-8・G-9 を hinton（1 枚 1 本）、G-6 を andrew、G-3・G-4・G-5 を bengio に割り当て直した。hinton の条件は hinton の base（3 枚に分けた 1 本）と比べる。
- hinton の base の 6 epoch 目が 0.546 に落ち、6 epoch の平均の差（−0.013）が 2 標準誤差（0.012）を少し超えた（2026-12-22 00:53）。調べた結果、3 枚の重みは 640 tensor すべてで一致、train の loss は andrew・bengio と同じ（16.50 と 16.51・16.50）、落ちたのは両手のクラスだけ（0.398。ほかの 2 台は 0.520・0.544）。分け方の誤りは見つからない。規則の 2 度目の判定（base が終わった時）を値を見てから行うため、次の仕事が自動で始まる仕掛け（自分が始めた待ちの pid 32468・32470）を止めた。
- hinton の base の 8 epoch 目が 0.573 に落ち、8 epoch の平均の差は −0.0129（2 標準誤差 0.0096）で、範囲の外に出た（2026-12-22 02:11。途中で見た値で、規則の判定は base が終わった時に行う）。調べた結果: 7 epoch 目の重みを andrew の GPU 1 枚で採点し直すと、hinton の 3 枚に分けた採点と同じ値になる（records/hinton_rule.json の rescore_epoch7_weights）。差は両手のクラスから出ている（−0.060。val の正解は 176 個で、左手 1181・右手 1271 より少ない）。右手は同じ（+0.001）、左手は hinton が高い（+0.021）。
- hinton の base（3 枚に分けた 1 本）が 2026-12-22 06:00 に終わった（rc 0、15 epoch、最良 0.6289 @ 11）。全 15 epoch で規則を当て、2 台の平均との差の平均 −0.0058、2 標準誤差 0.0068 で「余り誤差が無い」。queue/hinton_free を置き、G-7・G-8・G-9 を hinton の 1 枚 1 本で始めた（06:01）。途中の 6〜10 epoch では範囲の外（最大 −0.013）に出ていたことを併記する。
- hinton の GPU 2（G-8 が使う）に、本契約の外の使用が現れた（2026-12-22 11:25 に初めて見えた）。GPU 2 の使用は 22,502 MiB で、見えている compute プロセスは G-8 の 1 本（19,044 MiB）だけなので、約 3.4 GB は hinton の容器の外のものである。hinton の中のプロセスには見えず、止めていない（止める手段も無い）。同じころから G-8 が遅くなった（ep5 の 1600〜2400 micro で約 6.8 s/update、前の epoch は 2.45）。GPU 0・1（G-9・G-7）は変わらない。精度には関わらず、時間だけが延びる。利用者に伝えた。
