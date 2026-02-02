# Running chainlit with PM2

1. Move to chainlit env
```bash
conda activate chainlit
```
2. start chainlit with pm2

```bash
pm2 start "chainlit run app.py --port 8007" --name chainlit
```