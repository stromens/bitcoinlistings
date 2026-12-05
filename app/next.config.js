const path = require('path');

/** @type {import('next').NextConfig} */
const nextConfig = {
  distDir: process.env.NEXT_DIST_DIR || '.next',
  output: process.env.NEXT_OUTPUT_MODE,
  eslint: {
    ignoreDuringBuilds: true,
  },
  typescript: {
    ignoreBuildErrors: false,
  },
  images: { unoptimized: true },
  // search: ship the small deploy-time search files inside the search functions (read from disk on a cold start
  // instead of fetched over HTTP); the large product shards stay on the CDN
  experimental: {
    outputFileTracingIncludes: {
      '/api/search': ['./public/ps/meta.json', './public/ps/shopprof.json', './public/ps/shopidx.v8', './public/es/meta.json'],
      '/api/v1/products': ['./public/ps/meta.json', './public/ps/shopprof.json', './public/ps/shopidx.v8'],
    },
  },
  async redirects() {
    return [
      { source: '/verified', destination: '/recently-added', statusCode: 301 },
      { source: '/guide/coffee', destination: '/buy/coffee-tea', statusCode: 301 },
      { source: '/guide/clothing', destination: '/buy/clothing', statusCode: 301 },
      { source: '/guide/food-bitcoin', destination: '/buy/groceries', statusCode: 301 },
      { source: '/guide/hosting', destination: '/buy/web-hosting', statusCode: 301 },
      { source: '/guide/gift-cards', destination: '/gift-cards', statusCode: 301 },
      { source: '/guide/flights', destination: '/flights', statusCode: 301 },
      { source: '/guide/travel', destination: '/guide/travel-lightning', statusCode: 301 },
      { source: '/country/uk', destination: '/country/gb', statusCode: 301 },
      { source: '/country/usa', destination: '/country/us', statusCode: 301 },
      { source: '/country/ww', destination: '/countries', statusCode: 301 },
      { source: '/country/eu', destination: '/countries', statusCode: 301 },
    ];
  },
  env: { BLS_BUILT_AT: new Date().toISOString() },
};

module.exports = nextConfig;
