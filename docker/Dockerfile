FROM composer:2.8 AS composer

FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY application/package*.json ./
RUN npm ci --no-audit --no-fund
COPY application/ ./
RUN npm run build

FROM php:8.4-fpm-bookworm AS app
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq-dev libonig-dev unzip \
    && docker-php-ext-install -j"$(nproc)" pdo_pgsql mbstring opcache \
    && rm -rf /var/lib/apt/lists/*
COPY --from=composer /usr/bin/composer /usr/bin/composer
WORKDIR /var/www/html
COPY application/composer.json application/composer.lock ./
RUN composer install --no-dev --no-scripts --no-interaction --prefer-dist --optimize-autoloader
COPY application/ ./
COPY --from=frontend /build/public/build ./public/build
RUN composer dump-autoload --no-dev --no-scripts --optimize \
    && php artisan package:discover --ansi --no-interaction \
    && groupadd --gid 1000 app \
    && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin app \
    && mkdir -p storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache \
    && chown -R app:app storage bootstrap/cache
USER app
CMD ["php-fpm", "-F"]

FROM nginxinc/nginx-unprivileged:1.28-alpine AS nginx
COPY --from=app /var/www/html/public /var/www/html/public
COPY docker/nginx/default.conf /etc/nginx/conf.d/default.conf
