# Backend Deployment Guide - Koyeb

This guide covers deploying the UniverBot backend API to Koyeb.

## Prerequisites

1. **Koyeb Account**: Sign up at [https://app.koyeb.com](https://app.koyeb.com)
2. **GitHub Repository**: Backend code pushed to GitHub
3. **Environment Variables**: All required API keys and configuration values

## Quick Deploy

### Option 1: Deploy via Koyeb Dashboard (Recommended)

1. **Connect GitHub Repository**
   - Go to [Koyeb Dashboard](https://app.koyeb.com)
   - Click "Create Service" → "Deploy from GitHub"
   - Connect your GitHub account and select `univerbot-backend` repository
   - Choose the `main` branch

2. **Configure Build Settings**
   - **Builder**: Buildpack
   - **Build Command**: (Leave empty - will use requirements.txt automatically)
   - **Run Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

3. **Set Environment Variables**

   Go to "Environment Variables" section and add:

   ```
   # App Configuration
   PORT=8000
   DEBUG=false

   # Supabase Configuration
   SUPABASE_URL=https://upkowewymudqtouvmcrw.supabase.co
   SUPABASE_KEY=your-supabase-anon-key
   SUPABASE_SERVICE_ROLE_KEY=your-supabase-service-role-key

   # JWT Configuration
   JWT_SECRET=your-jwt-secret-key
   JWT_ALGORITHM=HS256

   # LLM Providers
   CEREBRAS_API_KEY=your-cerebras-api-key
   GEMINI_API_KEY=your-gemini-api-key
   GROQ_API_KEY=your-groq-api-key
   COHERE_API_KEY=your-cohere-api-key

   # Embedding Configuration
   EMBEDDING_SERVICE_URL=https://univerbot-embdedding.koyeb.app
   EMBEDDING_DIMENSION=384
   EMBEDDING_PROVIDER=microservice
   EMBEDDING_MODEL=all-MiniLM-L6-v2

   # RAG Settings
   CHUNK_SIZE=500
   CHUNK_OVERLAP=50
   TOP_K=7

   # CORS (Update with your Vercel domain)
   CORS_ORIGINS=*
   ```

4. **Configure Instance Type**
   - **Region**: Frankfurt (fra) or nearest region
   - **Instance Type**: Free (or upgrade as needed)

5. **Health Check Settings**
   - **Path**: `/health`
   - **Port**: 8000
   - **Initial Delay**: 30 seconds
   - **Interval**: 10 seconds

6. **Deploy**
   - Click "Deploy"
   - Wait for build and deployment (usually 2-5 minutes)
   - Your API will be available at: `https://your-app-name.koyeb.app`

### Option 2: Deploy via Koyeb CLI

1. **Install Koyeb CLI**

   ```bash
   # Windows (PowerShell)
   iwr https://cli.koyeb.com/install.ps1 -useb | iex

   # Mac/Linux
   curl -fsSL https://cli.koyeb.com/install.sh | sh
   ```

2. **Login to Koyeb**

   ```bash
   koyeb login
   ```

3. **Create Secrets for Environment Variables**

   ```bash
   koyeb secrets create supabase-url --value "https://upkowewymudqtouvmcrw.supabase.co"
   koyeb secrets create supabase-key --value "your-supabase-anon-key"
   koyeb secrets create supabase-service-role-key --value "your-service-role-key"
   koyeb secrets create jwt-secret --value "your-jwt-secret"
   koyeb secrets create cerebras-api-key --value "your-cerebras-key"
   koyeb secrets create gemini-api-key --value "your-gemini-key"
   koyeb secrets create groq-api-key --value "your-groq-key"
   koyeb secrets create cohere-api-key --value "your-cohere-key"
   ```

4. **Deploy Using koyeb.yaml**
   ```bash
   cd backend
   koyeb app init univerbot-backend --git github.com/your-username/univerbot-backend
   koyeb service create univerbot-backend -c koyeb.yaml
   ```

## Post-Deployment Configuration

### 1. Update Frontend Environment Variables

In your Vercel deployment, update `NEXT_PUBLIC_API_URL`:

```
NEXT_PUBLIC_API_URL=https://your-backend-app.koyeb.app
```

### 2. Configure CORS

Update the `CORS_ORIGINS` environment variable in Koyeb:

```
CORS_ORIGINS=https://your-frontend.vercel.app,https://your-frontend-*.vercel.app
```

This allows both production and preview deployments to access your API.

### 3. Update Supabase Configuration

In your Supabase dashboard:

- Add Koyeb URL to allowed redirect URLs
- Update authentication settings if needed

### 4. Test the Deployment

```bash
# Health check
curl https://your-backend-app.koyeb.app/health

# Root endpoint
curl https://your-backend-app.koyeb.app/
```

## Monitoring and Logs

### View Logs

```bash
# Via CLI
koyeb service logs univerbot-backend

# Via Dashboard
# Go to Service → Logs tab
```

### View Metrics

- Go to Service → Metrics tab
- Monitor CPU, Memory, Network usage

### View Deployment History

- Go to Service → Deployments tab
- View all deployment history and rollback if needed

## Scaling

### Horizontal Scaling

```bash
# Scale to multiple instances
koyeb service update univerbot-backend --scale 2
```

### Vertical Scaling

- Upgrade instance type in Dashboard
- Free tier: 512MB RAM, shared CPU
- Paid tiers: 1GB-16GB RAM, dedicated CPU

## Troubleshooting

### Build Fails

**Issue**: Build fails during dependency installation

**Solution**:

1. Check `requirements.txt` is in root directory
2. Ensure Python version is compatible (3.11 or 3.12)
3. Check build logs: `koyeb service logs univerbot-backend --build`

### App Crashes on Startup

**Issue**: Health check fails, app restarts

**Solution**:

1. Check all required environment variables are set
2. Verify Supabase connection: Check URL and keys
3. Check logs: `koyeb service logs univerbot-backend`
4. Ensure PORT environment variable is set to 8000

### Playwright/Crawl4AI Issues

**Issue**: Web scraping fails with Playwright errors

**Solution**:
Koyeb free tier may have limitations for Playwright. Consider:

1. Disable Crawl4AI features for free tier
2. Use alternative scraping method (requests + BeautifulSoup)
3. Upgrade to paid tier with more resources
4. Deploy scraping service separately

### CORS Errors

**Issue**: Frontend can't connect to backend

**Solution**:

1. Update `CORS_ORIGINS` environment variable
2. Include both production and preview URLs: `https://app.vercel.app,https://*.vercel.app`
3. Redeploy after updating CORS settings

### Database Connection Issues

**Issue**: Can't connect to Supabase

**Solution**:

1. Verify Supabase URL is correct
2. Check anon key has proper permissions
3. Ensure service role key is for admin operations
4. Check Supabase dashboard for connection limits

## Environment Variables Reference

| Variable                    | Required | Description                  | Example                   |
| --------------------------- | -------- | ---------------------------- | ------------------------- |
| `PORT`                      | Yes      | Port to run the application  | `8000`                    |
| `DEBUG`                     | No       | Enable debug mode            | `false`                   |
| `SUPABASE_URL`              | Yes      | Supabase project URL         | `https://xxx.supabase.co` |
| `SUPABASE_KEY`              | Yes      | Supabase anon key            | `eyJhbGc...`              |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes      | Supabase service role key    | `eyJhbGc...`              |
| `JWT_SECRET`                | Yes      | JWT signing secret           | `your-secret-key`         |
| `JWT_ALGORITHM`             | No       | JWT algorithm                | `HS256`                   |
| `CEREBRAS_API_KEY`          | No       | Cerebras AI API key          | `csk-...`                 |
| `GEMINI_API_KEY`            | Yes      | Google Gemini API key        | `AIza...`                 |
| `GROQ_API_KEY`              | No       | Groq API key                 | `gsk_...`                 |
| `COHERE_API_KEY`            | No       | Cohere API key               | `xxx`                     |
| `EMBEDDING_SERVICE_URL`     | Yes      | Embedding microservice URL   | `https://xxx.koyeb.app`   |
| `EMBEDDING_DIMENSION`       | No       | Embedding dimension          | `384`                     |
| `EMBEDDING_PROVIDER`        | No       | Embedding provider type      | `microservice`            |
| `CHUNK_SIZE`                | No       | Text chunk size              | `500`                     |
| `CHUNK_OVERLAP`             | No       | Text chunk overlap           | `50`                      |
| `TOP_K`                     | No       | Number of chunks to retrieve | `7`                       |
| `CORS_ORIGINS`              | No       | Allowed CORS origins         | `*` or specific URLs      |

## Best Practices

1. **Use Secrets**: Store sensitive keys as Koyeb secrets, not plain environment variables
2. **Monitor Logs**: Check logs regularly for errors
3. **Health Checks**: Keep health check endpoint simple and fast
4. **Resource Limits**: Monitor CPU/Memory usage and scale accordingly
5. **CORS Configuration**: Be specific with allowed origins in production
6. **Backup Keys**: Keep backup of all API keys in secure location
7. **Version Control**: Use Git tags for production deployments
8. **Gradual Rollout**: Test in staging before production deployment

## Cost Optimization

1. **Free Tier Usage**:
   - 1 service with 512MB RAM
   - Shared CPU
   - 2.5GB disk space
   - Enough for testing and small apps

2. **Upgrade When**:
   - High traffic (>1000 requests/hour)
   - Playwright/scraping needs
   - Need dedicated resources
   - Require multiple instances

3. **Cost Monitoring**:
   - Check usage dashboard monthly
   - Set up billing alerts
   - Monitor request metrics

## Security Checklist

- [ ] All API keys stored as secrets
- [ ] CORS configured with specific origins
- [ ] JWT secret is strong and unique
- [ ] Supabase service role key protected
- [ ] Debug mode disabled in production
- [ ] Rate limiting configured
- [ ] Input validation enabled
- [ ] HTTPS enforced (automatic on Koyeb)
- [ ] Environment variables documented
- [ ] Regular security updates applied

## Support

- **Koyeb Documentation**: https://docs.koyeb.com
- **Koyeb Community**: https://community.koyeb.com
- **Koyeb Status**: https://status.koyeb.com
- **FastAPI Docs**: https://fastapi.tiangolo.com

## Deployment Checklist

- [ ] GitHub repository connected
- [ ] All environment variables configured
- [ ] Supabase connection tested
- [ ] Health check endpoint working
- [ ] CORS configured correctly
- [ ] LLM providers tested (Cerebras, Gemini, Groq)
- [ ] Embedding service accessible
- [ ] Frontend API URL updated
- [ ] Production domain configured
- [ ] Monitoring set up
- [ ] Logs reviewed for errors
- [ ] Performance tested
- [ ] Backup plan ready

---

**Deployment URL**: `https://univerbot-backend-your-app-name.koyeb.app`

Your backend is now production-ready and deployed on Koyeb! 🚀
