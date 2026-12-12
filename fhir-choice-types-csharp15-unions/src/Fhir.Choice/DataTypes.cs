using System.Text.Json;
using System.Text.Json.Serialization;

namespace Fhir.Choice;

/// <summary>
/// Base of every modelled type. Anything this sample does not model (id, extension, and every element
/// not listed on the class) is kept in <see cref="Other"/> and written back unchanged.
/// </summary>
public abstract class Element
{
    [JsonExtensionData]
    public Dictionary<string, JsonElement>? Other { get; set; }
}

public sealed class Quantity : Element
{
    public FhirDecimal? Value { get; set; }
    public string? Comparator { get; set; }
    public string? Unit { get; set; }
    [JsonPropertyName("system")] public string? CodeSystem { get; set; }
    public string? Code { get; set; }
}

public sealed class Coding : Element
{
    [JsonPropertyName("system")] public string? CodeSystem { get; set; }
    public string? Version { get; set; }
    public string? Code { get; set; }
    public string? Display { get; set; }
    public bool? UserSelected { get; set; }
}

public sealed class CodeableConcept : Element
{
    public List<Coding>? Coding { get; set; }
    public string? Text { get; set; }
}

public sealed class Range : Element
{
    public Quantity? Low { get; set; }
    public Quantity? High { get; set; }
}

public sealed class Ratio : Element
{
    public Quantity? Numerator { get; set; }
    public Quantity? Denominator { get; set; }
}

public sealed class Period : Element
{
    public string? Start { get; set; }
    public string? End { get; set; }
}

public sealed class SampledData : Element
{
    public Quantity? Origin { get; set; }
    public FhirDecimal? Period { get; set; }
    public FhirDecimal? Factor { get; set; }
    public FhirDecimal? LowerLimit { get; set; }
    public FhirDecimal? UpperLimit { get; set; }
    public int? Dimensions { get; set; }
    public string? Data { get; set; }
}

public sealed class Reference : Element
{
    [JsonPropertyName("reference")] public string? Target { get; set; }
    public string? Type { get; set; }
    public string? Display { get; set; }
}

/// <summary>
/// A FHIR decimal, kept exactly as it was written. FHIR requires the precision to survive ("1.00" is not "1.0",
/// and "1.0E+2" is not "100"), and allows numbers that System.Decimal cannot hold, so the text is the value and
/// the number is a view of it.
/// </summary>
[JsonConverter(typeof(FhirDecimalConverter))]
public readonly partial record struct FhirDecimal
{
    private readonly string? _text;

    private FhirDecimal(string text) => _text = text;

    public FhirDecimal(decimal value) => _text = value.ToString(System.Globalization.CultureInfo.InvariantCulture);

    public string Text => _text ?? "0";

    public static FhirDecimal Parse(string text) =>
        Syntax().IsMatch(text) ? new FhirDecimal(text) : throw new FormatException($"'{text}' is not a FHIR decimal.");

    /// <summary>The number for arithmetic, when System.Decimal can hold it.</summary>
    public bool TryGetDecimal(out decimal value) => decimal.TryParse(
        Text, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out value);

    public static implicit operator FhirDecimal(decimal value) => new(value);

    public override string ToString() => Text;

    [System.Text.RegularExpressions.GeneratedRegex(@"^-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?$")]
    private static partial System.Text.RegularExpressions.Regex Syntax();
}

public sealed class FhirDecimalConverter : JsonConverter<FhirDecimal>
{
    public override FhirDecimal Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        if (reader.TokenType != JsonTokenType.Number) throw new JsonException("A FHIR decimal must be a JSON number.");
        ReadOnlySpan<byte> raw = reader.HasValueSequence ? System.Buffers.BuffersExtensions.ToArray(reader.ValueSequence) : reader.ValueSpan;
        return FhirDecimal.Parse(System.Text.Encoding.UTF8.GetString(raw));
    }

    public override void Write(Utf8JsonWriter writer, FhirDecimal value, JsonSerializerOptions options) =>
        writer.WriteRawValue(value.Text);
}

/// <summary>
/// FHIR time ("14:30:00") and dateTime ("2026", "2026-11", "2026-11-02T09:30:00+00:00") are JSON strings, and so is
/// FHIR string. A union needs three distinct C# types to hold them apart, so the two temporal ones get a wrapper.
/// The text is kept as written: a partial date has no DateTimeOffset.
/// </summary>
[JsonConverter(typeof(FhirTimeConverter))]
public readonly record struct FhirTime(string Text);

[JsonConverter(typeof(FhirDateTimeConverter))]
public readonly record struct FhirDateTime(string Text);

public sealed class FhirTimeConverter : JsonConverter<FhirTime>
{
    public override FhirTime Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options) =>
        new(reader.GetString() ?? throw new JsonException("A FHIR time must be a string."));
    public override void Write(Utf8JsonWriter writer, FhirTime value, JsonSerializerOptions options) => writer.WriteStringValue(value.Text);
}

public sealed class FhirDateTimeConverter : JsonConverter<FhirDateTime>
{
    public override FhirDateTime Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options) =>
        new(reader.GetString() ?? throw new JsonException("A FHIR dateTime must be a string."));
    public override void Write(Utf8JsonWriter writer, FhirDateTime value, JsonSerializerOptions options) => writer.WriteStringValue(value.Text);
}
