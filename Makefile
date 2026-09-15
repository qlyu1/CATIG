.DEFAULT_GOAL := help
.NOTPARALLEL:

PROJECT_DIR := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
COMPOSE := docker compose --env-file "$(PROJECT_DIR)/.env" -f "$(PROJECT_DIR)/deploy/compose.yml"
SERVICES ?=
ADMIN_USER ?= admin
BUILD_ARGS ?=

ifneq ($(strip $(filter-out api worker frontend,$(SERVICES))),)
$(error SERVICES accepts only api, worker and frontend)
endif

.PHONY: help build push check pull up deploy stop down ps logs admin

help:
	@printf '%s\n' \
	  'Image build and production deployment:' \
	  '  make build    Build backend/frontend images using scripts/build.sh' \
	  '  make push     Build both images, then push after successful builds' \
	  '  make check    Validate Compose configuration and show image names' \
	  '  make pull     Pull published images' \
	  '  make up       Start services / apply configuration without building' \
	  '  make deploy   Pull images, start services, then show status' \
	  '  make stop     Stop services, keeping containers and data' \
	  '  make down     Remove project containers/network, keeping runtime data' \
	  '  make ps       Show service status' \
	  '  make logs     Follow the last 100 log lines' \
	  '  make admin    Create an administrator (interactive password)' \
	  '' \
	  'Examples: make deploy SERVICES="api worker"' \
	  '          make build BUILD_ARGS="--tag 2026.09.15 --platform linux/amd64"' \
	  '          make logs SERVICES=worker' \
	  '          make admin ADMIN_USER=moryu' \
	  'Stop/update services in a maintenance window after active tasks finish.'

build:
	"$(PROJECT_DIR)/scripts/build.sh" $(BUILD_ARGS)

push:
	"$(PROJECT_DIR)/scripts/build.sh" --push $(BUILD_ARGS)

check:
	@test -f "$(PROJECT_DIR)/.env" || { printf '%s\n' 'Missing .env: copy .env.example to .env and configure it before deployment.' >&2; exit 1; }
	@$(COMPOSE) config --quiet
	@$(COMPOSE) config --images

pull: check
	$(COMPOSE) pull $(SERVICES)

up: check
	$(COMPOSE) up -d --no-build $(SERVICES)

# Keep pull and up sequential, including when make is invoked with -j.
deploy: check
	$(COMPOSE) pull $(SERVICES)
	$(COMPOSE) up -d --no-build $(SERVICES)
	$(COMPOSE) ps $(SERVICES)

stop:
	$(COMPOSE) stop $(SERVICES)

down:
	$(COMPOSE) down

ps:
	$(COMPOSE) ps $(SERVICES)

logs:
	$(COMPOSE) logs --follow --tail 100 $(SERVICES)

admin:
	$(COMPOSE) exec api vivo-sgrna-admin create "$(ADMIN_USER)"
