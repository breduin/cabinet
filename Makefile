SHELL := /bin/bash
COMPOSE := docker compose
TEST_COMPOSE := docker compose -f docker-compose.yml -f docker-compose.test.yml

.PHONY: help env up down stop restart logs build ps migrate makemigrations test test-e2e shell superuser load-demo

help:
	@echo "Основные команды:"
	@echo "  make up              — собрать и запустить контейнеры (web + PostgreSQL)"
	@echo "  make down            — остановить и удалить контейнеры"
	@echo "  make stop            — остановить контейнеры без удаления"
	@echo "  make restart         — перезапустить стек"
	@echo "  make logs            — логи веб-приложения (follow)"
	@echo "  make build           — пересобрать образы"
	@echo "  make ps              — статус контейнеров"
	@echo "  make migrate         — применить миграции"
	@echo "  make makemigrations  — создать миграции"
	@echo "  make test            — бэкенд-тесты Django"
	@echo "  make test-e2e        — E2E-тесты Playwright против поднятого стека"
	@echo "  make load-demo       — загрузить демо-данные из data/demo.json"
	@echo "  make superuser       — создать суперпользователя"
	@echo "  make shell           — Django shell в контейнере"

env:
	@if [ ! -f .env ]; then cp .env.example .env; echo '.env создан из .env.example — при необходимости отредактируйте'; fi

up: env
	$(COMPOSE) up -d --build --wait

down:
	$(COMPOSE) down

stop:
	$(COMPOSE) stop

restart: down up

logs:
	$(COMPOSE) logs -f --tail=200 web

build: env
	$(COMPOSE) build

ps: env
	$(COMPOSE) ps

migrate: env
	$(COMPOSE) exec web python manage.py migrate

makemigrations: env
	$(COMPOSE) exec web python manage.py makemigrations

test: env
	$(COMPOSE) up -d --wait db
	$(COMPOSE) run --rm web python manage.py test buyer -v 2

test-e2e: env
	$(COMPOSE) up -d --build --wait
	$(TEST_COMPOSE) --profile e2e run --rm e2e

shell: env
	$(COMPOSE) exec web python manage.py shell

superuser: env
	$(COMPOSE) exec web python manage.py createsuperuser

load-demo: env
	$(COMPOSE) exec web python manage.py load_demo
