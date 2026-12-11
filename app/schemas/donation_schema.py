from marshmallow import Schema, fields, validate


class DonationCreateSchema(Schema):
    title = fields.Str(required=True, validate=validate.Length(min=3, max=160))
    description = fields.Str(load_default="", validate=validate.Length(max=2000))
    category = fields.Str(load_default="", validate=validate.Length(max=80))
    ai_suggested_category = fields.Str(load_default="", validate=validate.Length(max=80))
    ai_confirmed = fields.Bool(load_default=True)
    quantity = fields.Int(required=True, validate=validate.Range(min=1, max=100000))
    unit = fields.Str(load_default="packets", validate=validate.Length(min=1, max=40))
    servings = fields.Int(load_default=None, allow_none=True, validate=validate.Range(min=1, max=100000))
    expiry_hours = fields.Int(load_default=4, validate=validate.Range(min=1, max=168))
    storage_note = fields.Str(load_default="Kept covered in clean containers", validate=validate.Length(max=250))
    allergen_info = fields.Str(load_default="None declared", validate=validate.Length(max=200))
    image_url = fields.Str(load_default="", validate=validate.Length(max=300))
    donor_safety_confirmed = fields.Bool(load_default=True)
    address = fields.Str(required=True, validate=validate.Length(min=2, max=250))
    city = fields.Str(load_default="Nagpur", validate=validate.Length(max=100))
    latitude = fields.Float(load_default=None, allow_none=True, validate=validate.Range(min=-90, max=90))
    longitude = fields.Float(load_default=None, allow_none=True, validate=validate.Range(min=-180, max=180))


class DonationUpdateSchema(Schema):
    title = fields.Str(validate=validate.Length(min=3, max=160))
    description = fields.Str(validate=validate.Length(max=2000))
    quantity = fields.Int(validate=validate.Range(min=1, max=100000))
    servings = fields.Int(validate=validate.Range(min=1, max=100000))
    storage_note = fields.Str(validate=validate.Length(max=250))
    allergen_info = fields.Str(validate=validate.Length(max=200))


class RequestCreateSchema(Schema):
    requested_quantity = fields.Int(load_default=None, allow_none=True, validate=validate.Range(min=1, max=100000))
    estimated_pickup_minutes = fields.Int(load_default=45, validate=validate.Range(min=5, max=480))
    message = fields.Str(load_default="", validate=validate.Length(max=300))


class RequestDecisionSchema(Schema):
    action = fields.Str(required=True, validate=validate.OneOf(["accept", "reject", "cancel"]))


class StatusTransitionSchema(Schema):
    status = fields.Str(required=True)
    pickup_code = fields.Str(load_default="", validate=validate.Length(max=12))
    beneficiaries_served = fields.Int(load_default=None, allow_none=True, validate=validate.Range(min=0, max=100000))
    distribution_note = fields.Str(load_default="", validate=validate.Length(max=300))
