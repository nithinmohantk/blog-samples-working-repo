# The whole sample in one image: .NET 11 SDK, sources, and the projects already built.
FROM mcr.microsoft.com/dotnet/sdk:11.0
WORKDIR /sample
COPY . .
RUN dotnet build tests/SelfTest -c Release -nologo -v q \
 && dotnet build tests/Corpus -c Release -nologo -v q \
 && dotnet build tests/Hapi -c Release -nologo -v q \
 && dotnet build tests/FirelyCompare -c Release -nologo -v q
ENTRYPOINT ["bash", "docker/run-in-container.sh"]
