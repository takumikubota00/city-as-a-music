# city as a music を公開する

1. MacにGitHub Desktopを用意し、GitHubにサインインします。
2. 公開用ZIPを展開します。GitHub Desktop の File → New Repository で Name を `city-as-a-music` とし、保存場所を指定して作成します。
3. 展開したZIPの**中身**を新しいリポジトリにコピーします。Finderでは ⌘ + Shift + . で隠しファイルも表示し、`.github` と `.gitignore` を含めます。`index.html` と `assets` がリポジトリ直下に並びます。
4. GitHub Desktopで変更を確認し、Summary に「初回公開」と入力して Commit to main を押します。Publish repository を押し、「Keep this code private」のチェックを外して公開します。
5. GitHubのリポジトリで Settings → Pages → Build and deployment → Source に **GitHub Actions** を指定します。
6. Actions → Publish street ensemble → Run workflow から main を選んで実行します。完了すると実行結果の github-pages に作品URL、Summary の Download QR code に配布用PNGが出ます。

通常の公開URLは `https://ユーザー名.github.io/city-as-a-music/` です。QRコードは楽譜モードを開きます。スマホで「音を出してはじめる」をタップしてください。別アプリから戻ったときは再生ボタンで続きから再開できます。

[GitHub Pagesの公開元の設定](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
