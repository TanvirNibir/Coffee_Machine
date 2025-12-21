# Automatic Deployment Guide - Render.com

## Quick Setup (One-Time)

Your code is now pushed to GitHub and ready for automatic deployment. Follow these steps to enable automatic deployment to Render:

### Step 1: Connect Repository to Render

1. Go to [Render Dashboard](https://dashboard.render.com)
2. Click **"New +"** button
3. Select **"Blueprint"**
4. Connect your GitHub account if not already connected
5. Select repository: `TanvirNibir/Coffee_Machine`
6. Click **"Apply"**

### Step 2: Render Auto-Detects Configuration

Render will automatically:
- Detect `render.yaml` in your repository
- Create a PostgreSQL database (`coffee-machine-db`)
- Create a web service (`coffee-machine-pos`)
- Set all environment variables from `render.yaml`
- Configure automatic deployments

### Step 3: Initial Deployment

Render will:
1. Build Docker image from `Dockerfile`
2. Run database migrations automatically (`flask db upgrade`)
3. Start the web service with Gunicorn
4. Provide you with a live URL (e.g., `https://coffee-machine-pos.onrender.com`)

### Step 4: Verify Deployment

Once deployed:
1. Visit your Render dashboard
2. Check the service logs to ensure migrations ran successfully
3. Access your application at the provided URL
4. Login with default credentials:
   - Username: `admin`
   - Password: `admin123`
   - ⚠️ **Change this password immediately after first login!**

## Automatic Deployment Flow

After initial setup, **every push to the `main` branch** will automatically:

1. ✅ Trigger a new deployment
2. ✅ Build a fresh Docker image
3. ✅ Run database migrations
4. ✅ Deploy the new version
5. ✅ Health check ensures service is running

**No manual steps required!**

## Deployment Files

- ✅ `render.yaml` - Render service configuration (already configured)
- ✅ `Dockerfile` - Container build instructions (already configured)
- ✅ `.gitignore` - Excludes unnecessary files (already configured)

## Troubleshooting

### If migrations fail:
- Check that migrations directory exists in repository
- If needed, initialize migrations locally and push:
  ```bash
  flask db init
  flask db migrate -m "Initial migration"
  git add migrations/
  git commit -m "Add initial migrations"
  git push origin main
  ```

### If deployment fails:
- Check Render service logs for error messages
- Verify all environment variables are set correctly
- Ensure PostgreSQL database is created and accessible

### Database Connection Issues:
- Verify `DATABASE_URL` is automatically set from the database service
- Check database service is running in Render dashboard

## Environment Variables (Auto-Configured)

These are automatically set from `render.yaml`:
- `FLASK_ENV=production`
- `FLASK_DEBUG=False`
- `SECRET_KEY` (auto-generated)
- `DATABASE_URL` (from database service)
- `SESSION_COOKIE_SECURE=True`
- `PREFERRED_URL_SCHEME=https`
- `LOG_LEVEL=INFO`

## Manual Deployment (If Needed)

If automatic deployment is disabled, you can manually trigger:
1. Go to Render dashboard
2. Select your service
3. Click "Manual Deploy" → "Deploy latest commit"

## Cost Information

- **Starter Plan**: Free tier available (with limitations)
- **PostgreSQL Starter**: Free tier available
- See [Render Pricing](https://render.com/pricing) for details

