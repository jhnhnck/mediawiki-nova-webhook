FROM php:8.4-fpm AS mediawiki-base

ENV TZ='America/New_York'
ENV APP_HOME='/app'
ENV LANG='en_US.UTF-8'

ARG ASSETS='.dev/assets'
ARG MEDIAWIKI_MAJOR_VERSION='1.46'
ARG MEDIAWIKI_BRANCH='REL1_46'

# system packages
RUN --mount=type=cache,sharing=locked,target=/var/lib/apt \
    --mount=type=cache,sharing=locked,target=/var/cache/apt \
    set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        git \
        zsh; \
    bash -c 'mkdir -p $APP_HOME/{mediawiki,logs}';

SHELL [ "/usr/bin/zsh", "-euc" ]

# PHP extensions
COPY --from=mlocati/php-extension-installer /usr/bin/install-php-extensions /usr/local/bin/
RUN --mount=type=cache,sharing=locked,target=/var/lib/apt \
    --mount=type=cache,sharing=locked,target=/var/cache/apt \
    install-php-extensions \
        @composer \
        apcu \
        calendar \
        exif \
        intl \
        mysqli \
        sockets \
        wikidiff2 \
        zip;

# php-fpm configuration tweaks
RUN printf '%s\n' \
        'error_reporting = E_ALL' \
        'log_errors = On' \
        'display_errors = On' \
        | tee -a /usr/local/etc/php/conf.d/php-config.ini;

RUN usermod -d $APP_HOME www-data; \
    chown -R www-data:www-data $APP_HOME; \
    chmod -R +220 $APP_HOME;

USER www-data
WORKDIR $APP_HOME/mediawiki

# Code patches (as needed)
# COPY --chown=www-data:www-data $ASSETS/patches $APP_HOME/patches

# MediaWiki core and "included" extensions
RUN --mount=type=cache,target=$APP_HOME/.cache/composer \
    git clone --no-recurse-submodules --depth=1 --branch "$MEDIAWIKI_BRANCH" https://gerrit.wikimedia.org/r/mediawiki/core.git .; \
    git submodule update --init --recursive -- \
        skins/Vector; \
    mkdir -p trash; \
    composer update;

# assets
COPY --chown=www-data:www-data $ASSETS/LocalSettings.php $APP_HOME/mediawiki/LocalSettings.new
COPY --chown=www-data:www-data --chmod=770 $ASSETS/entry.zsh $APP_HOME/entry.zsh

# setup extension

FROM mediawiki-base AS mediawiki

# https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook
COPY --chown=www-data:www-data \
    --exclude=.dev --exclude=vendor --exclude=.build \
    . ./extensions/NovaWebhook/

WORKDIR $APP_HOME
CMD ["zsh", "./entry.zsh"]

FROM mediawiki AS checks
WORKDIR $APP_HOME/mediawiki/extensions/NovaWebhook
RUN composer install --no-interaction --prefer-dist
ENV MW_INSTALL_PATH='/app/mediawiki'
CMD ["sh", "-ec", "composer check && composer phan"]

FROM mediawiki-base AS package-tests
COPY --chown=www-data:www-data .build/package-install/NovaWebhook/ ./extensions/NovaWebhook/
COPY --chown=www-data:www-data tests/packaging/ArchiveSmokeTest.php /app/package-tests/ArchiveSmokeTest.php
COPY --chown=www-data:www-data tests/doubles/ /app/package-tests/doubles/
ENV NOVA_PACKAGE_TESTS='/app/package-tests/ArchiveSmokeTest.php'
WORKDIR $APP_HOME
CMD ["zsh", "./entry.zsh"]
