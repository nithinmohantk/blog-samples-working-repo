using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.Json.Serialization.Metadata;

namespace Fhir.Choice;

public static class FhirJson
{
    /// <summary>C# case type to FHIR type name. The JSON property is the choice prefix plus this name, capitalised.</summary>
    public static readonly IReadOnlyDictionary<Type, string> TypeNames = new Dictionary<Type, string>
    {
        [typeof(Quantity)] = "Quantity",
        [typeof(CodeableConcept)] = "CodeableConcept",
        [typeof(string)] = "string",
        [typeof(bool)] = "boolean",
        [typeof(int)] = "integer",
        [typeof(Range)] = "Range",
        [typeof(Ratio)] = "Ratio",
        [typeof(SampledData)] = "SampledData",
        [typeof(FhirTime)] = "time",
        [typeof(FhirDateTime)] = "dateTime",
        [typeof(Period)] = "Period",
        [typeof(Reference)] = "Reference",
    };

    public static JsonSerializerOptions Options { get; } = Create();

    public static JsonSerializerOptions Create(bool expandChoices = true)
    {
        var resolver = new DefaultJsonTypeInfoResolver();
        if (expandChoices) resolver.Modifiers.Add(ExpandChoices);
        return new JsonSerializerOptions
        {
            PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
            DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
            TypeInfoResolver = resolver,
        };
    }

    /// <summary>
    /// Replaces each [FhirChoice] property with one JSON property per case of its union: value becomes
    /// valueQuantity, valueString, valueBoolean and so on. The case list is read from the union itself (one public
    /// constructor per case), so the union declaration stays the only place the list is written down.
    /// </summary>
    public static void ExpandChoices(JsonTypeInfo info)
    {
        if (info.Kind != JsonTypeInfoKind.Object) return;

        for (int index = info.Properties.Count - 1; index >= 0; index--)
        {
            JsonPropertyInfo original = info.Properties[index];
            FhirChoiceAttribute? choice = original.AttributeProvider?
                .GetCustomAttributes(typeof(FhirChoiceAttribute), inherit: false)
                .OfType<FhirChoiceAttribute>()
                .FirstOrDefault();
            if (choice is null) continue;

            Type union = Nullable.GetUnderlyingType(original.PropertyType) ?? original.PropertyType;
            if (!union.IsDefined(typeof(UnionAttribute), inherit: false))
                throw new InvalidOperationException($"{info.Type.Name}.{original.Name} is marked [FhirChoice] but {union.Name} is not a union.");

            Func<object, object?> read = original.Get
                ?? throw new InvalidOperationException($"{info.Type.Name}.{original.Name} has no getter.");
            Action<object, object?> write = original.Set
                ?? throw new InvalidOperationException($"{info.Type.Name}.{original.Name} has no setter.");
            PropertyInfo held = union.GetProperty("Value")
                ?? throw new InvalidOperationException($"{union.Name} has no Value property.");

            info.Properties.RemoveAt(index);
            int insertAt = index;
            foreach (ConstructorInfo constructor in union.GetConstructors())
            {
                Type caseType = constructor.GetParameters()[0].ParameterType;
                if (!TypeNames.TryGetValue(caseType, out string? fhirName))
                    throw new InvalidOperationException($"{union.Name} has a case of type {caseType.Name}, which has no FHIR type name in FhirJson.TypeNames.");

                string jsonName = choice.Name + char.ToUpperInvariant(fhirName[0]) + fhirName[1..];
                Type jsonType = caseType.IsValueType ? typeof(Nullable<>).MakeGenericType(caseType) : caseType;
                JsonPropertyInfo property = info.CreateJsonPropertyInfo(jsonType, jsonName);

                // Write: this property exists only while the union holds this case.
                property.Get = owner =>
                    read(owner) is { } current && held.GetValue(current) is { } value && value.GetType() == caseType ? value : null;
                property.ShouldSerialize = (_, value) => value is not null;

                // Read: wrap the value in the union. A second value[x] on the same element is an error in FHIR.
                property.Set = (owner, value) =>
                {
                    if (value is null) return;
                    if (read(owner) is { } current && held.GetValue(current) is { } already)
                        throw new JsonException(
                            $"{info.Type.Name} has more than one {choice.Name}[x]: {choice.Name}{Capital(TypeNames[already.GetType()])} and {jsonName}.");
                    write(owner, constructor.Invoke([value]));
                };

                info.Properties.Insert(insertAt++, property);
            }
        }
    }

    private static string Capital(string name) => char.ToUpperInvariant(name[0]) + name[1..];

    public static string Write<T>(T resource) => JsonSerializer.Serialize(resource, Options);

    public static T Read<T>(string json) =>
        JsonSerializer.Deserialize<T>(json, Options) ?? throw new JsonException("The document is the JSON literal null.");
}
