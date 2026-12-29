FROM nginx:stable-alpine
COPY nginx.conf /etc/nginx/nginx.conf
COPY www/ /srv/sortlist/
USER nginx
ENTRYPOINT ["nginx"]
CMD ["-g", "daemon off;"]
