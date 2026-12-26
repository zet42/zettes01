# Install

~~~bash
{ pkg update -y && pkg install -y git &&
git clone https://github.com/zet42/zettes01 ~/clipper &&
bash ~/clipper/install.sh; }
~~~

# Isi Groq key

~~~bash
{ mkdir -p ~/clipper/secretkey &&
printf 'GROQ API key: ' && read -rs k && echo &&
printf '%s\n' "$k" >> ~/clipper/secretkey/.groq_key &&
chmod 600 ~/clipper/secretkey/.groq_key; }
~~~

# Isi token upload

Taruh NB.*.json dan PLHQ.*.json di folder Download, lalu:

~~~bash
{ mkdir -p ~/clipper/upload/.ytup &&
cp ~/storage/shared/Download/NB.*.json ~/storage/shared/Download/PLHQ.*.json ~/clipper/upload/.ytup/ &&
chmod 600 ~/clipper/upload/.ytup/*.json; }
~~~

Setelah berhasil, hapus file token dari Download.
