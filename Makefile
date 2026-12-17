AVARE_VERSION ?= 3.14.9

IMAGE_NAME_REPO ?= avare_repo
IMAGE_NAME_WEATHER ?= avare_weather

.PHONY: all build_repo build_weather test

all: build_repo build_weather

build_repo:
	docker build \
		--tag "$(IMAGE_NAME_REPO):$(AVARE_VERSION)" \
		--tag "$(IMAGE_NAME_REPO):latest" \
		-f repo/Dockerfile .

build_weather:
	docker build \
		--tag "$(IMAGE_NAME_WEATHER):$(AVARE_VERSION)" \
		--tag "$(IMAGE_NAME_WEATHER):latest" \
		-f weather/Dockerfile .

test:
	python3 -m unittest discover -s tests -v
