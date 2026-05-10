from sqladmin import ModelView
from database.models import Channel, Plan, Price, User, Config


class UserAdmin(ModelView, model=User):
    name = "User"
    name_plural = "Users"
    icon = "fa-solid fa-user"

    column_list = [
        User.id,
        User.telegram_id,
        User.full_name,
        User.plan,
        User.balance,
        User.daily_tokens,
        User.general_tokens,
        User.phone_number,
        User.is_active,
        User.updated_at,
        User.created_at,
    ]

    column_searchable_list = [
        User.full_name,
        User.phone_number,
    ]

    column_sortable_list = [
        User.id,
        User.balance,
        User.created_at,
        User.updated_at,
    ]

    form_columns = [
        User.telegram_id,
        User.full_name,
        User.is_active,
        User.balance,
        User.daily_tokens,
        User.general_tokens,
        User.daily_token_used_at,
        User.phone_number,
        User.plan,
    ]

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True
    can_export = True

    page_size = 25


class PlanAdmin(ModelView, model=Plan):
    name = "Plan"
    name_plural = "Plans"
    icon = "fa-solid fa-folder"

    column_list = [
        Plan.id,
        Plan.name,
        Plan.referral_bonus,
        Plan.daily_tokens,
        Plan.monthly_price,
    ]

    column_searchable_list = [
        Plan.name,
    ]

    column_sortable_list = [
        Plan.id,
        Plan.monthly_price,
        Plan.daily_tokens,
    ]

    form_columns = [
        Plan.name,
        Plan.referral_bonus,
        Plan.daily_tokens,
        Plan.monthly_price,
    ]

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True
    can_export = True

    page_size = 25


class PriceAdmin(ModelView, model=Price):
    name = "Price"
    name_plural = "Prices"
    icon = "fa-solid fa-coins"

    column_list = [
        Price.id,
        Price.tokens_count,
        Price.price,
        Price.created_at,
    ]

    column_sortable_list = [
        Price.id,
        Price.tokens_count,
        Price.price,
        Price.created_at,
    ]

    form_columns = [
        Price.tokens_count,
        Price.price,
    ]

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True
    can_export = True

    page_size = 25


class ConfigAdmin(ModelView, model=Config):
    name = "Config"
    name_plural = "Config"
    icon = "fa-solid fa-gear"

    column_list = [
        Config.id,
        Config.default_plan_id,
        Config.bonus_general_tokens,
        Config.bonus_tokens,
        Config.bonus_tokens_for_referral_user,
        Config.updated_at,
    ]

    column_sortable_list = [
        Config.id,
        Config.updated_at,
    ]

    form_columns = [
        Config.default_plan_id,
        Config.bonus_general_tokens,
        Config.bonus_tokens,
        Config.bonus_tokens_for_referral_user,
    ]

    can_create = True
    can_edit = True
    can_delete = False
    can_view_details = True
    can_export = True

    page_size = 25


class ChannelAdmin(ModelView, model=Channel):
    name = "Channel"
    name_plural = "Channels"
    icon = "fa-solid fa-table"

    column_list = [
        Channel.id,
        Channel.username,
        Channel.is_active
    ]

    column_sortable_list = [
        Channel.id,
    ]

    form_columns = [
        Channel.username,
        Channel.is_active
    ]

    can_create = True
    can_edit = True
    can_delete = False
    can_view_details = True
    can_export = True

    page_size = 25