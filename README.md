# Picalmo v2.2.37 一般版

[English overview and build instructions](README.en.md)

初回はWindowsの表示言語に合わせて起動します（日本語以外は英語）。右上の「Language / 言語」で次回起動時の言語を変更できます。作成済みのPSA・PSMは両方の言語で開けます。

Picalmo（ピカルモ、旧名 PhotoScanMovie）は、Windowsで写真を編集し、オフラインで閲覧できるアルバムと、音楽・字幕付きのMP4スライドショウを作成できます。

## Windows 用 ZIP を使う方

ZIP全体を書き込み可能な場所へ展開し、Picalmo フォルダー内の Picalmo.exe を起動します。FFmpeg は同梱されます。各タブの「ヘルプ」から説明書（F1）とショートカットキー一覧（F2）を開けます。日本語3冊をまとめた Picalmo-Manual.pdf も同梱しています。

## 一般版ソースからビルドする方

一般版ソースZIPを新しいフォルダーに展開します。通常版の64ビットPython 3.12、3.13、3.14のいずれかとTcl/Tkをインストールし、Build-exe.bat を実行してください。初回はネット接続が必要です。詳しくは SetupGuide.html に記載しています。

ビルドすると dist/Picalmo/ にアプリ本体、FFmpegの3本、説明書、ライセンス文書が入り、dist/Picalmo-v2.2.37-Windows.zip ができます。ソースから起動するには Run-source.bat を実行します。

## 改変・再配布

Picalmo本体と専用アイコンはMITライセンスです。原著作権表示と許諾文を添えて、利用、改変、再配布できます。第三者製ソフトウェアと説明書用写真の扱いは THIRD_PARTY.md を参照してください。
