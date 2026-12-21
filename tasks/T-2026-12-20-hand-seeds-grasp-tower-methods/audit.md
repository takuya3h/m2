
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
