/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "export",          // plain HTML/CSS/JS files: host anywhere for free (Cloudflare Pages)
  trailingSlash: true,
  images: { unoptimized: true },
  poweredByHeader: false,
};
export default nextConfig;
