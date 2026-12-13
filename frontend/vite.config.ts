import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
import {defineConfig} from 'vitest/config'
export default defineConfig({plugins:[react(),tailwind()],server:{proxy:{'/api':{target:'http://127.0.0.1:8000',ws:true}}},test:{environment:'jsdom',include:['src/**/*.test.tsx']}})
