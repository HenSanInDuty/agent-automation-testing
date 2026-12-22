# Phase 6 ops (phiên chính, user đồng ý 2026-12-18 qua AskUserQuestion)

$ docker volume ls | grep loki/grafana
auto-at-ui_grafana-data
auto-at-ui_loki-data

$ docker volume rm auto-at-ui_loki-data auto-at-ui_grafana-data
auto-at-ui_loki-data
auto-at-ui_grafana-data

$ docker image rm auto-at-loki:local auto-at-grafana:local
Untagged: auto-at-loki:local
Deleted: sha256:9fa8c3eeb519f12bf9bf20bda9f0a14443536387efec7d19da6ab865ac1653a7
Untagged: auto-at-grafana:local
Deleted: sha256:13d9c07665ba2a29f903cbd26d81d63b7a4a43132bdd303a3b76e670ff87bbcd

$ sed -i /^GRAFANA_/d .env (chỉ 3 khoá, không in giá trị)
3
1

$ volumes còn lại
auto-at-ui_clickhouse-data
auto-at-ui_fluent-bit-buffer
- .env dòng chú thích 101 "Local Grafana administrator only" cũng xoá (còn lại 0 chỗ nhắc grafana)
