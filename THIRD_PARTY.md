# Picalmo の配布物

本体のソース、独自アイコン、説明書の本文には LICENSE.txt の MIT ライセンスを適用します。説明書の操作例に使用した写真は提供者のものです。操作説明画面の一部として同梱しています。写真単体の利用許諾は提供者にご確認ください。

## 動画処理

Windows版は Gyan FFmpeg Essentials の ffmpeg.exe、ffprobe.exe、ffplay.exe を別プロセスとして使用します。Gyan のビルドには GPL のコンポーネントが含まれ、配布元は GPL v3 としています。ライセンス本文は licenses/GPL-3.0.txt にあります。

Windows ZIP を公開する方は、同梱する各バイナリに対応する完全なソース（組み込みライブラリ、パッチ、ビルドを制御するスクリプトを含む）を用意し、バイナリのダウンロード場所に対応ソースの入手先と取得方法を明記してください。一般版ソースZIPに収録したものは Picalmo のソースです。FFmpeg バイナリの対応ソースは、採用したビルドについて別途提供してください。ビルド時に各実行ファイルのバージョン、構成、SHA-256 を licenses/build-versions.txt に記録します。

- https://www.gyan.dev/ffmpeg/builds/
- https://ffmpeg.org/legal.html
- https://www.gnu.org/licenses/gpl-3.0.html

## 実行環境

Python、Tcl/Tk、Pillow、NumPy、OpenCV、fontTools、tkinterdnd2 と TkDND、および PyInstaller のブートローダーには各配布元のライセンスが適用されます。OpenCVホイールにも同梱ライブラリがあります。Windows版の licenses フォルダーと各パッケージ付属の著作権表示・条件を合わせて配布してください。公開前に実際のビルドに含まれる DLL、フォント、ライセンス文書と提供する対応ソースを照合してください。

Gyan版9.1 Essentialsに付属する依存関係の一覧を ffmpeg/ffmpeg-9.1-essentials_build-manifest.txt に収録しました。FFmpeg本体のリビジョンは 74e4393595 です。OpenCVに付属する動画用DLLは別途OpenCVの配布条件をご確認ください。
