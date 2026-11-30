FROM node:24-bookworm-slim
WORKDIR /study
COPY package*.json ./
RUN npm ci --ignore-scripts --omit=dev
COPY database.mjs .
CMD ["node","database.mjs"]
