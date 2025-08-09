import discord
from discord import app_commands
import sqlite3
import math

TOKEN = "MTQwMzgxNDA3NzI4MDY4MjE0Ng.GA1g3R.y8-Y0BIObDuw6bZt1tammjQoCeaRqtSgQ2fjfE"
ALLOWED_ROLE = "Bot Manager"  # Change to your allowed role name

# ───────────────────────────────
# Database setup
# ───────────────────────────────
conn = sqlite3.connect("items.db")
c = conn.cursor()
c.execute("""
CREATE TABLE IF NOT EXISTS items (
    name TEXT PRIMARY KEY,
    price REAL
)
""")
conn.commit()

# ───────────────────────────────
# Bot setup
# ───────────────────────────────
class MyBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        await self.tree.sync()

bot = MyBot()

# ───────────────────────────────
# Helper functions
# ───────────────────────────────
def get_all_item_names():
    c.execute("SELECT name FROM items")
    return [row[0] for row in c.fetchall()]

def role_check(user):
    return any(role.name == ALLOWED_ROLE for role in user.roles)

# ───────────────────────────────
# /calculate with autocomplete
# ───────────────────────────────
@bot.tree.command(name="odds", description="Multiply numbers, then multiply by amount, then price lookup.")
@app_commands.describe(
    numbers="Space-separated list of numbers (x values)",
    item="The item name",
    amount="Amount of the item"
)
async def calculate(interaction: discord.Interaction, numbers: str, item: str, amount: int):
    try:
        num_list = [float(n) for n in numbers.split()]
        if not num_list:
            await interaction.response.send_message("You must provide at least one number.", ephemeral=True)
            return
        
        y = round(math.prod(num_list),2)
        total_quantity = y * amount

        c.execute("SELECT price FROM items WHERE name = ?", (item.lower(),))
        result = c.fetchone()
        
        if result is None:
            await interaction.response.send_message(f"Item '{item}' not found in the database.", ephemeral=True)
            return
        
        price_per_item = result[0]
        total_worth = total_quantity * price_per_item

        await interaction.response.send_message(
            f"Odds return: {y}\n"
            f"Potential {item} amount: {total_quantity}\n"
            f"Price per {item}: ${price_per_item:,}\n"
            f"**Total worth:** ${total_worth:,}"
        )
    except ValueError:
        await interaction.response.send_message("Invalid number format. Please enter valid numbers.", ephemeral=True)

@calculate.autocomplete("item")
async def item_autocomplete(interaction: discord.Interaction, current: str):
    items = get_all_item_names()
    return [
        app_commands.Choice(name=name, value=name)
        for name in items if current.lower() in name.lower()
    ][:25]

# ───────────────────────────────
# /additem (role restricted)
# ───────────────────────────────
@bot.tree.command(name="additem", description="Add a new item and price to the database.")
@app_commands.describe(
    item="The name of the item",
    price="The price of the item"
)
async def additem(interaction: discord.Interaction, item: str, price: float):
    if not role_check(interaction.user):
        await interaction.response.send_message(
            f"You do not have permission to use this command. Required role: {ALLOWED_ROLE}.",
            ephemeral=True
        )
        return

    c.execute("INSERT OR REPLACE INTO items VALUES (?, ?)", (item.lower(), price))
    conn.commit()
    await interaction.response.send_message(f"✅ Item '{item}' set with price ${price:,}.")

# ───────────────────────────────
# /removeitem (role restricted)
# ───────────────────────────────
@bot.tree.command(name="removeitem", description="Remove an item from the database.")
@app_commands.describe(item="The name of the item to remove")
async def removeitem(interaction: discord.Interaction, item: str):
    if not role_check(interaction.user):
        await interaction.response.send_message(
            f"You do not have permission to use this command. Required role: {ALLOWED_ROLE}.",
            ephemeral=True
        )
        return

    c.execute("DELETE FROM items WHERE name = ?", (item.lower(),))
    conn.commit()
    await interaction.response.send_message(f"🗑️ Item '{item}' removed from the database.")

@removeitem.autocomplete("item")
async def removeitem_autocomplete(interaction: discord.Interaction, current: str):
    items = get_all_item_names()
    return [
        app_commands.Choice(name=name, value=name)
        for name in items if current.lower() in name.lower()
    ][:25]

# ───────────────────────────────
# /changeprice (role restricted)
# ───────────────────────────────
@bot.tree.command(name="changeprice", description="Change the price of an existing item.")
@app_commands.describe(item="The name of the item", price="The new price")
async def changeprice(interaction: discord.Interaction, item: str, price: float):
    if not role_check(interaction.user):
        await interaction.response.send_message(
            f"You do not have permission to use this command. Required role: {ALLOWED_ROLE}.",
            ephemeral=True
        )
        return

    c.execute("UPDATE items SET price = ? WHERE name = ?", (price, item.lower()))
    conn.commit()
    await interaction.response.send_message(f"💰 Price of '{item}' updated to ${price:,}.")

@changeprice.autocomplete("item")
async def changeprice_autocomplete(interaction: discord.Interaction, current: str):
    items = get_all_item_names()
    return [
        app_commands.Choice(name=name, value=name)
        for name in items if current.lower() in name.lower()
    ][:25]

# ───────────────────────────────
# /listitems (paginated + looping)
# ───────────────────────────────
class ItemListView(discord.ui.View):
    def __init__(self, pages, author):
        super().__init__(timeout=60)
        self.pages = pages
        self.current_page = 0
        self.author = author

    async def update_message(self, interaction):
        embed = discord.Embed(title="📜 Available items", description=self.pages[self.current_page], color=0x00ffcc)
        embed.set_footer(text=f"Page {self.current_page + 1} of {len(self.pages)}")
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Previous", style=discord.ButtonStyle.primary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.author:
            await interaction.response.send_message("You can't control this pagination.", ephemeral=True)
            return
        self.current_page = (self.current_page - 1) % len(self.pages)  # Loop backwards
        await self.update_message(interaction)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.primary)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.author:
            await interaction.response.send_message("You can't control this pagination.", ephemeral=True)
            return
        self.current_page = (self.current_page + 1) % len(self.pages)  # Loop forwards
        await self.update_message(interaction)

@bot.tree.command(name="listitems", description="List all items and their prices.")
async def listitems(interaction: discord.Interaction):
    c.execute("SELECT name, price FROM items ORDER BY name ASC")
    rows = c.fetchall()

    if not rows:
        await interaction.response.send_message("No items found in the database.")
        return

    # Create pages of 10 items
    pages = []
    for i in range(0, len(rows), 10):
        chunk = rows[i:i+10]
        page_text = "\n".join([f"**{name}**: ${price:,}" for name, price in chunk])
        pages.append(page_text)

    view = ItemListView(pages, interaction.user)
    embed = discord.Embed(title="📜 Available items", description=pages[0], color=0x00ffcc)
    embed.set_footer(text=f"Page 1 of {len(pages)}")
    await interaction.response.send_message(embed=embed, view=view)

# ───────────────────────────────
bot.run(TOKEN)