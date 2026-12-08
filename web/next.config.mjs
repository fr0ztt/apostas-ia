/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "export",       // site estático: a Vercel só serve ficheiros, sem servidor
  trailingSlash: true,
  images: { unoptimized: true },
};

export default nextConfig;
