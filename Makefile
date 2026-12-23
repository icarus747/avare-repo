AVARE_VERSION ?= 3.14.9

IMAGE_NAME_REPO ?= avare_repo
IMAGE_NAME_WEATHER ?= avare_weather

.PHONY: all build_repo build_weather test clean clean-all delete-repo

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

clean:
        - docker rmi -f $$(docker images --filter "reference=*avare*" -q) 2>/dev/null

clean-all: clean delete-repo

delete-repo:
        find ./config -maxdepth 1 -mindepth 1 -type d ! -name 'nginx' -exec sudo rm -rf {} + && \
        find ./config/nginx -maxdepth 1 -mindepth 1  ! -name 'site-confs' -exec sudo rm -rf {} + && \
        sudo rm -rf config/nginx/site-confs/default.conf.sample 
