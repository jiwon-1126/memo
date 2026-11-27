# -*- mode: ruby -*-
# vi: set ft=ruby :

Vagrant.configure("2") do |config|
  config.vm.define "app-server" do |server|
    server.vm.box = "bento/ubuntu-24.04"
    server.vm.hostname = "prod-server"

    server.vm.provider "virtualbox" do |vb|
      vb.name = "3tier-cf-tunnel-server"
      vb.memory = "2048"
      vb.cpus = 2
    end

    server.vm.provision "shell", inline: <<-SHELL
      set -e
      export DEBIAN_FRONTEND=noninteractive

      apt-get update
      apt-get install -y curl ca-certificates

      curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
      sh /tmp/get-docker.sh
      rm -f /tmp/get-docker.sh

      systemctl enable --now docker

      usermod -aG docker vagrant

      ARCH="$(dpkg --print-architecture)"
      curl -fsSL \
        "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-${ARCH}.deb" \
        -o /tmp/cloudflared.deb

      apt-get install -y /tmp/cloudflared.deb
      rm -f /tmp/cloudflared.deb

      echo "=========================================="
      docker --version
      docker compose version
      cloudflared --version
      echo "[app-server] Docker 및 cloudflared 설치 완료"
      echo "=========================================="
    SHELL
  end
end